package net.hydra.assistant.vm

import android.app.Application
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import net.hydra.assistant.data.AdminDeviceDto
import net.hydra.assistant.data.AppNotificationDto
import net.hydra.assistant.data.AdminUserDto
import net.hydra.assistant.data.Api
import net.hydra.assistant.data.ApiException
import net.hydra.assistant.data.AutomationDto
import net.hydra.assistant.data.AutomationProposalDto
import net.hydra.assistant.data.AutomationRunDto
import net.hydra.assistant.data.BootstrapDto
import net.hydra.assistant.data.HostDto
import net.hydra.assistant.data.BriefingDto
import net.hydra.assistant.data.ConversationDetailDto
import net.hydra.assistant.data.ConversationDto
import net.hydra.assistant.data.DevicesDto
import net.hydra.assistant.data.EnrollmentDto
import net.hydra.assistant.data.InviteDto
import net.hydra.assistant.data.MediaAttachmentDto
import net.hydra.assistant.data.MessageDto
import net.hydra.assistant.data.OnboardingStatusDto
import net.hydra.assistant.data.RailwayDto
import net.hydra.assistant.data.SecureStore
import net.hydra.assistant.notify.NativeNotifications
import net.hydra.assistant.data.SseEvent
import net.hydra.assistant.data.TaskCardDto

enum class Phase { BOOTING, NO_SERVER, NEEDS_ONBOARDING, READY, ERROR }

/** Local phone readings shown on the Hub; refreshed at most every 60 s. */
data class PhoneStats(
    val batteryPercent: Int?,
    val batteryTempC: Double?,
    val network: String,
    val freeGb: Double?,
    val totalGb: Double?,
    val updatedAt: Long,
)

class AppViewModel(app: Application) : AndroidViewModel(app) {

    private val store = SecureStore(app)
    val api = Api(store)

    var serverUrl by mutableStateOf(store.get(KEY_URL) ?: DEFAULT_URL)
        private set
    var pin by mutableStateOf(store.get(KEY_PIN).orEmpty())
        private set
    var insecure by mutableStateOf(store.get(KEY_INSECURE) == "1")
        private set

    var phase by mutableStateOf(Phase.BOOTING)
        private set
    var busy by mutableStateOf(false)
        private set
    var checking by mutableStateOf(false)
        private set
    var message by mutableStateOf<String?>(null)
        private set

    /** Result of the last successful connection check. */
    var status by mutableStateOf<OnboardingStatusDto?>(null)
        private set

    var bootstrap by mutableStateOf<BootstrapDto?>(null)
        private set
    var enrollmentAllowed by mutableStateOf(false)
        private set

    var conversations by mutableStateOf<List<ConversationDto>>(emptyList())
        private set
    var current by mutableStateOf<ConversationDetailDto?>(null)
        private set
    var currentId by mutableStateOf<String?>(null)
        private set

    var streaming by mutableStateOf(false)
        private set
    /** Last real processing stage reported by the server (never invented). */
    var stageText by mutableStateOf<String?>(null)
        private set
    /** Language from the user's profile: drives STT and TTS. */
    var profileLanguage by mutableStateOf("pl")
        private set

    // ---- voice preferences (persisted locally, never sent as content)
    var voiceSpeed by mutableStateOf((store.get(KEY_VOICE_SPEED) ?: "1.0").toFloat())
        private set
    var voicePitch by mutableStateOf((store.get(KEY_VOICE_PITCH) ?: "1.0").toFloat())
        private set
    var autoSpeak by mutableStateOf(store.get(KEY_AUTO_SPEAK) == "1")
        private set
    var vadSilenceMs by mutableStateOf((store.get(KEY_VAD_SILENCE) ?: "1200").toInt())
        private set
    var ttsVoice by mutableStateOf(store.get(KEY_TTS_VOICE))
        private set
    var bargeInEnabled by mutableStateOf(store.get(KEY_BARGE) == "1")
        private set
    var bargeSensitivity by mutableStateOf((store.get(KEY_BARGE_SENS) ?: "1.0").toFloat())
        private set
    var voiceLength by mutableStateOf(store.get(KEY_VOICE_LENGTH) ?: "normal")
        private set

    fun updateProfileLanguage(code: String) {
        val lang = if (code.lowercase().startsWith("en")) "en" else "pl"
        profileLanguage = lang
        viewModelScope.launch {
            runCatching { api.putPreferences(mapOf("language" to JsonPrimitive(lang))) }
        }
    }

    fun updateVoiceSpeed(value: Float) {
        voiceSpeed = value.coerceIn(0.5f, 2.0f)
        store.put(KEY_VOICE_SPEED, voiceSpeed.toString())
    }

    fun updateVoicePitch(value: Float) {
        voicePitch = value.coerceIn(0.5f, 2.0f)
        store.put(KEY_VOICE_PITCH, voicePitch.toString())
    }

    fun updateAutoSpeak(value: Boolean) {
        autoSpeak = value
        store.put(KEY_AUTO_SPEAK, if (value) "1" else "0")
    }

    fun updateVadSilence(ms: Int) {
        vadSilenceMs = ms.coerceIn(600, 2500)
        store.put(KEY_VAD_SILENCE, vadSilenceMs.toString())
    }

    fun updateTtsVoice(name: String?) {
        ttsVoice = name
        if (name.isNullOrBlank()) store.remove(KEY_TTS_VOICE) else store.put(KEY_TTS_VOICE, name)
    }

    fun updateBargeIn(value: Boolean) {
        bargeInEnabled = value
        store.put(KEY_BARGE, if (value) "1" else "0")
    }

    fun updateBargeSensitivity(value: Float) {
        bargeSensitivity = value.coerceIn(0.6f, 1.6f)
        store.put(KEY_BARGE_SENS, bargeSensitivity.toString())
    }

    fun updateVoiceLength(value: String) {
        if (value !in setOf("short", "normal", "detailed")) return
        voiceLength = value
        store.put(KEY_VOICE_LENGTH, value)
        viewModelScope.launch {
            runCatching { api.putPreferences(mapOf("voice_length" to JsonPrimitive(value))) }
        }
    }
    var draftAssistant by mutableStateOf("")
        private set
    /** Verified routing metadata of the last answer: provider + concrete model. */
    var lastProvider by mutableStateOf<String?>(null)
        private set
    /** True when the model claimed a vendor identity that we cannot verify. */
    var identityClaim by mutableStateOf(false)
        private set
    var taskCards by mutableStateOf<List<TaskCardDto>>(emptyList())
        private set
    var proposals by mutableStateOf<List<AutomationProposalDto>>(emptyList())
        private set

    /** Images attached to the next message (already uploaded, owner-scoped). */
    var pendingAttachments by mutableStateOf<List<MediaAttachmentDto>>(emptyList())
        private set
    var uploading by mutableStateOf(false)
        private set
    /** Decoded images for the conversation, keyed by media id. */
    var imageCache by mutableStateOf<Map<String, Bitmap>>(emptyMap())
        private set

    var automations by mutableStateOf<List<AutomationDto>>(emptyList())
        private set
    var automationRuns by mutableStateOf<Map<String, List<AutomationRunDto>>>(emptyMap())
        private set

    var adminUnlocked by mutableStateOf(false)
        private set
    var adminBusy by mutableStateOf(false)
        private set
    var enrollment by mutableStateOf<EnrollmentDto?>(null)
        private set
    var adminUsersList by mutableStateOf<List<AdminUserDto>>(emptyList())
        private set
    var adminDevicesList by mutableStateOf<List<AdminDeviceDto>>(emptyList())
        private set

    var railway by mutableStateOf<RailwayDto?>(null)
        private set
    var briefing by mutableStateOf<BriefingDto?>(null)
        private set
    var devices by mutableStateOf<DevicesDto?>(null)
        private set

    // ---- Hub (centrum dowodzenia)
    var host by mutableStateOf<HostDto?>(null)
        private set
    var hostLoading by mutableStateOf(false)
        private set
    var hostError by mutableStateOf<String?>(null)
        private set
    /** Local clock (epoch ms) of the last successful host read. */
    var hostUpdatedAt by mutableStateOf<Long?>(null)
        private set
    var phone by mutableStateOf<PhoneStats?>(null)
        private set
    /** In-memory history for the sparklines: one point per successful read (max 60). */
    var latencyHistory by mutableStateOf<List<Double>>(emptyList())
        private set
    var requestsHistory by mutableStateOf<List<Int>>(emptyList())
        private set
    /** True once the entry cascade played; it must not replay on every refresh. */
    var hubIntroPlayed by mutableStateOf(false)
    private var hostJob: Job? = null
    private var hostInFlight = false
    private var lastHostReadAt = 0L

    var selectedModel by mutableStateOf("hydra-auto")
        private set

    private var streamJob: Job? = null

    val hasSession: Boolean
        get() = store.get(KEY_PAIRED) == "1"

    init {
        api.configure(serverUrl, pin, insecure)
        refresh()
    }

    // ------------------------------------------------------------------ settings

    fun saveServer(url: String, fingerprint: String, allowInsecure: Boolean) {
        persistConnection(url, fingerprint, allowInsecure)
        refresh()
    }

    /** Persist connection settings without re-checking (used by the wizard). */
    fun persistConnection(url: String, fingerprint: String, allowInsecure: Boolean) {
        serverUrl = url.trim().trimEnd('/')
        pin = fingerprint.trim()
        insecure = allowInsecure
        store.put(KEY_URL, serverUrl)
        if (pin.isEmpty()) store.remove(KEY_PIN) else store.put(KEY_PIN, pin)
        store.put(KEY_INSECURE, if (insecure) "1" else "0")
        api.configure(serverUrl, pin, insecure)
    }

    /**
     * Step 1 of onboarding: prove the URL is reachable, that TLS works, and that
     * the far side actually speaks the HYDRA API.
     */
    fun checkServer(url: String, fingerprint: String, allowInsecure: Boolean) {
        if (url.isBlank()) {
            message = "Podaj adres serwera."
            return
        }
        persistConnection(url, fingerprint, allowInsecure)
        viewModelScope.launch {
            checking = true
            message = null
            status = null
            try {
                val s = api.status()
                status = s
                enrollmentAllowed = s.enrollmentAllowed
                when {
                    !s.needsOnboarding -> {
                        phase = Phase.READY
                        store.put(KEY_PAIRED, "1")
                        loadBootstrap()
                        loadConversations()
                        loadRailway()
                    }
                    !s.compatible -> {
                        // Legacy instance: pairing still works, new profiles do not.
                        phase = Phase.NEEDS_ONBOARDING
                        message = "Serwer odpowiada, ale działa w starszej wersji API " +
                            "(${s.api?.version ?: 0}). Możesz tylko podłączyć istniejący profil."
                    }
                    else -> phase = Phase.NEEDS_ONBOARDING
                }
            } catch (e: Exception) {
                status = null
                phase = Phase.NO_SERVER
                message = describe(e)
            } finally {
                checking = false
            }
        }
    }

    fun resetServer() {
        status = null
        message = null
        phase = Phase.NEEDS_ONBOARDING
    }

    val canCreateProfile: Boolean
        get() {
            val s = status ?: return false
            if (!s.compatible) return false
            return s.registrationOpen
        }

    fun setModel(model: String) {
        selectedModel = model
    }

    // ------------------------------------------------------------------ lifecycle

    fun refresh() {
        viewModelScope.launch {
            busy = true
            message = null
            try {
                val status: OnboardingStatusDto = api.status()
                enrollmentAllowed = status.enrollmentAllowed
                if (!status.needsOnboarding) {
                    phase = Phase.READY
                    store.put(KEY_PAIRED, "1")
                    loadBootstrap()
                    loadConversations()
                    loadRailway()
                    loadAutomations()
                } else {
                    phase = Phase.NEEDS_ONBOARDING
                }
            } catch (e: Exception) {
                phase = if (hasSession) Phase.ERROR else Phase.NO_SERVER
                message = describe(e)
            } finally {
                busy = false
            }
        }
    }

    fun onboard(displayName: String, code: String) {
        viewModelScope.launch {
            busy = true
            message = null
            try {
                api.onboard(displayName, code)
                store.put(KEY_PAIRED, "1")
                phase = Phase.READY
                loadBootstrap()
                loadConversations()
                loadRailway()
            } catch (e: Exception) {
                message = describe(e)
            } finally {
                busy = false
            }
        }
    }

    fun logoutLocal() {
        store.remove(KEY_PAIRED)
        store.remove("cookies")
        bootstrap = null
        conversations = emptyList()
        current = null
        currentId = null
        status = null
        phase = Phase.NEEDS_ONBOARDING
        refresh()
    }

    private suspend fun loadBootstrap() {
        try {
            bootstrap = api.bootstrap()
            runCatching { NativeNotifications.syncNow(getApplication()) }
            runCatching {
                val prefs = api.preferences()
                (prefs["language"] as? kotlinx.serialization.json.JsonPrimitive)
                    ?.contentOrNull?.takeIf { it.isNotBlank() }?.let {
                        profileLanguage = if (it.lowercase().startsWith("en")) "en" else "pl"
                    }
            }
            bootstrap?.let { b ->
                if (b.aliases.isNotEmpty() && selectedModel !in b.aliases) selectedModel = b.aliases.first()
            }
        } catch (e: Exception) {
            message = describe(e)
        }
    }

    fun loadConversations(query: String = "") {
        viewModelScope.launch {
            try {
                conversations = api.conversations(query)
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun loadRailway() {
        viewModelScope.launch {
            try {
                briefing = api.briefing()
                railway = briefing?.routes?.firstOrNull()?.data ?: runCatching { api.railway() }.getOrNull()
            } catch (_: Exception) {
                railway = null
            }
        }
    }

    // ------------------------------------------------------------------ hub

    /** One read of the host snapshot. Keeps the previous payload on failure. */
    fun loadHost(force: Boolean = false) {
        // Single flight: startup used to fire three parallel reads (resume,
        // polling tick 0 and the Hub's own LaunchedEffect), which appended the
        // same point to the sparkline history three times.
        if (hostInFlight) return
        val now = System.currentTimeMillis()
        if (!force && now - lastHostReadAt < 5_000) return
        hostInFlight = true
        viewModelScope.launch {
            hostLoading = true
            try {
                val fresh = api.host()
                host = fresh
                hostError = null
                hostUpdatedAt = now
                lastHostReadAt = now
                fresh.avgLatencyMs?.let { latencyHistory = (latencyHistory + it).takeLast(60) }
                requestsHistory = (requestsHistory + fresh.requestsToday).takeLast(60)
            } catch (e: Exception) {
                // Keep the last good reading so the Hub can show it with its time.
                hostError = describe(e)
            } finally {
                hostLoading = false
                hostInFlight = false
            }
        }
    }

    /**
     * Host every 30 s (60 samples = 30 minutes of history); phone sensors every
     * 60 s, which is the slowest cadence the Hub is allowed to use.
     */
    fun startHostPolling() {
        if (hostJob?.isActive == true) return
        hostJob = viewModelScope.launch {
            var tick = 0
            while (isActive) {
                loadHost(force = tick == 0)
                if (tick % 2 == 0) refreshPhoneStats()
                tick += 1
                delay(30_000)
            }
        }
    }

    fun stopHostPolling() {
        hostJob?.cancel()
        hostJob = null
    }

    /** Called when the app returns to the foreground. */
    fun onForeground() {
        refreshPhoneStats()
        if (hasSession) loadHost()
    }

    fun refreshHub() {
        refreshPhoneStats()
        loadHost(force = true)
    }

    fun refreshPhoneStats() {
        val ctx = getApplication<Application>()
        val now = System.currentTimeMillis()
        val battery = runCatching {
            ctx.registerReceiver(null, android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED))
        }.getOrNull()
        val level = battery?.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = battery?.getIntExtra(android.os.BatteryManager.EXTRA_SCALE, -1) ?: -1
        val percent = if (level >= 0 && scale > 0) level * 100 / scale else null
        val tenths = battery?.getIntExtra(android.os.BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE)
            ?: Int.MIN_VALUE
        val temp = if (tenths != Int.MIN_VALUE) tenths / 10.0 else null

        val cm = ctx.getSystemService(Application.CONNECTIVITY_SERVICE) as? android.net.ConnectivityManager
        val caps = cm?.activeNetwork?.let { cm.getNetworkCapabilities(it) }
        val network = when {
            caps == null -> "brak"
            caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) -> "Wi-Fi"
            caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_CELLULAR) -> "komórkowa"
            caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_ETHERNET) -> "Ethernet"
            else -> "inne"
        }
        val freeGb = runCatching {
            val stat = android.os.StatFs(android.os.Environment.getDataDirectory().path)
            stat.availableBytes / 1024.0 / 1024.0 / 1024.0
        }.getOrNull()
        val totalGb = runCatching {
            val stat = android.os.StatFs(android.os.Environment.getDataDirectory().path)
            stat.totalBytes / 1024.0 / 1024.0 / 1024.0
        }.getOrNull()

        phone = PhoneStats(
            batteryPercent = percent,
            batteryTempC = temp,
            network = network,
            freeGb = freeGb,
            totalGb = totalGb,
            updatedAt = now,
        )
    }

    // ------------------------------------------------------------------ conversations

    fun newConversation(onReady: (String) -> Unit) {
        viewModelScope.launch {
            busy = true
            try {
                val conv = api.createConversation(selectedModel)
                conversations = listOf(conv) + conversations
                openConversation(conv.id)
                onReady(conv.id)
            } catch (e: Exception) {
                message = describe(e)
            } finally {
                busy = false
            }
        }
    }

    fun openConversation(id: String) {
        currentId = id
        draftAssistant = ""
        lastProvider = null
        identityClaim = false
        taskCards = emptyList()
        proposals = emptyList()
        stageText = null
        viewModelScope.launch {
            try {
                val detail = api.conversation(id)
                // Defensive: the API already hides internal tool rows, but a
                // cached response or an older build must not leak them either.
                val visible = detail.messages.filter { it.role != "tool" && it.kind != "tool" }
                current = detail.copy(messages = visible)
                visible.forEach { m ->
                    (m.meta?.attachments.orEmpty()).forEach { a -> loadImage(a.id) }
                }
                detail.conversation.model?.let { if (it.isNotBlank()) selectedModel = it }
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun attachImage(context: android.content.Context, uri: Uri) {
        viewModelScope.launch {
            uploading = true
            message = null
            try {
                val resolver = context.contentResolver
                val mime = resolver.getType(uri) ?: "image/jpeg"
                val bytes = resolver.openInputStream(uri)?.use { it.readBytes() }
                    ?: throw IllegalStateException("Nie mogę odczytać pliku")
                if (bytes.size > 8 * 1024 * 1024) {
                    message = "Obraz jest za duży (limit 8 MB)."
                    return@launch
                }
                val uploaded = api.uploadMedia(bytes, mime)
                pendingAttachments = pendingAttachments + MediaAttachmentDto(
                    id = uploaded.id, mime = uploaded.mime,
                    width = uploaded.width, height = uploaded.height,
                )
                loadImage(uploaded.id)
            } catch (e: Exception) {
                message = describe(e)
            } finally {
                uploading = false
            }
        }
    }

    /** Uploads a recording, returns the transcript and deletes the file. */
    fun transcribeRecording(file: java.io.File, language: String, onText: (String) -> Unit) {
        viewModelScope.launch {
            transcribing = true
            message = null
            try {
                val bytes = file.readBytes()
                val result = api.transcribe(bytes, "audio/mp4", language)
                if (result.text.isBlank()) {
                    message = "Nie rozpoznałem mowy. Spróbuj ponownie, bliżej mikrofonu."
                } else {
                    onText(result.text)
                }
            } catch (e: Exception) {
                message = describe(e)
            } finally {
                transcribing = false
                file.delete()
            }
        }
    }

    var transcribing by mutableStateOf(false)
        private set

    var notifications by mutableStateOf<List<AppNotificationDto>>(emptyList())
        private set

    fun loadNotifications() {
        viewModelScope.launch {
            runCatching { notifications = api.notificationHistory() }
        }
    }

    fun acknowledgeNotification(id: Long) {
        viewModelScope.launch {
            runCatching { api.markAcknowledged(id) }
            notifications = notifications.map {
                if (it.id == id) it.copy(acknowledgedAt = "now", readAt = it.readAt ?: "now") else it
            }
        }
    }

    fun clearAttachments() {
        pendingAttachments = emptyList()
    }

    fun removeAttachment(id: String) {
        pendingAttachments = pendingAttachments.filterNot { it.id == id }
    }

    fun loadImage(mediaId: String) {
        if (imageCache.containsKey(mediaId)) return
        viewModelScope.launch {
            try {
                val bytes = api.mediaBytes(mediaId)
                val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                if (bitmap != null) imageCache = imageCache + (mediaId to bitmap)
            } catch (_: Exception) {
                // A missing image must not break the conversation.
            }
        }
    }

    fun send(text: String, voice: Boolean = false) {
        val id = currentId ?: return
        if ((text.isBlank() && pendingAttachments.isEmpty()) || streaming) return
        val outgoing = pendingAttachments
        val optimistic = current?.messages.orEmpty() + MessageDto(
            id = -System.currentTimeMillis(),
            role = "user",
            content = text.trim().ifBlank { "Co widać na załączonym obrazie?" },
            meta = if (outgoing.isEmpty()) null else
                net.hydra.assistant.data.MessageMetaDto(attachments = outgoing),
        )
        pendingAttachments = emptyList()
        current = current?.copy(messages = optimistic)
        draftAssistant = ""
        streaming = true
        message = null
        identityClaim = false
        taskCards = emptyList()

        streamJob = viewModelScope.launch {
            try {
                api.streamMessage(id, text.trim(), selectedModel,
                    outgoing.map { it.id }, voice) { event ->
                    when (event) {
                        is SseEvent.Stage -> stageText = stageLabel(event.stage, event.ms)
                        is SseEvent.Chunk -> draftAssistant += event.text
                        is SseEvent.Message -> draftAssistant = event.content
                        is SseEvent.Done -> {
                            lastProvider = listOfNotNull(event.provider, event.model)
                                .filter { it.isNotBlank() }
                                .joinToString(" · ")
                                .ifBlank { null }
                            identityClaim = event.identityClaim
                            stageText = null
                            taskCards = event.tasks
                            if (event.automations.isNotEmpty()) {
                                proposals = event.automations
                                loadAutomations()
                            }
                            // The server's final text is authoritative: it has
                            // tool JSON stripped and task ids replaced.
                            val finalText = event.content ?: draftAssistant
                            if (finalText.isNotBlank()) {
                                current = current?.let { detail ->
                                    detail.copy(
                                        messages = detail.messages + MessageDto(
                                            id = event.messageId ?: -System.currentTimeMillis(),
                                            role = "assistant",
                                            content = finalText,
                                            model = event.model,
                                            provider = event.provider,
                                            tokens = event.tokens,
                                        )
                                    )
                                }
                                draftAssistant = ""
                            }
                        }
                        is SseEvent.Failure -> message = event.error
                    }
                }
            } catch (e: Exception) {
                if (e !is kotlinx.coroutines.CancellationException) message = describe(e)
            } finally {
                streaming = false
                stageText = null
                loadConversations()
                runCatching { NativeNotifications.syncNow(getApplication()) }
            }
        }
    }

    fun stopStreaming() {
        api.cancelStream()
        streamJob?.cancel()
        streaming = false
    }

    fun refreshTask(id: String) {
        viewModelScope.launch {
            try {
                val obj = api.taskStatus(id)
                val status = obj["status"]?.jsonPrimitive?.contentOrNull
                val title = obj["title"]?.jsonPrimitive?.contentOrNull
                if (status != null) {
                    taskCards = taskCards.map {
                        if (it.id == id) it.copy(status = status, title = title ?: it.title) else it
                    }
                }
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun cancelTask(id: String) {
        viewModelScope.launch {
            try {
                api.taskAction(id, "cancel")
                refreshTask(id)
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun deleteConversation(id: String) {
        viewModelScope.launch {
            try {
                api.deleteConversation(id)
                conversations = conversations.filterNot { it.id == id }
                if (currentId == id) {
                    currentId = null
                    current = null
                }
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun renameConversation(id: String, title: String) {
        viewModelScope.launch {
            try {
                api.renameConversation(id, title)
                conversations = conversations.map { if (it.id == id) it.copy(title = title) else it }
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    // ------------------------------------------------------------------ account

    fun loadDevices() {
        viewModelScope.launch {
            try {
                devices = api.devices()
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun createPairCode(onCode: (String) -> Unit) {
        viewModelScope.launch {
            try {
                onCode(api.pairCode().code)
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun revokeDevice(id: String) {
        viewModelScope.launch {
            try {
                api.revokeDevice(id)
                loadDevices()
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun setMemoryEnabled(enabled: Boolean) {
        viewModelScope.launch {
            try {
                api.putPreferences(mapOf("memory_enabled" to JsonPrimitive(enabled)))
                bootstrap = bootstrap?.copy(memoryEnabled = enabled)
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun clearMessage() {
        message = null
    }

    // ------------------------------------------------------------------ automations

    fun loadAutomations() {
        viewModelScope.launch {
            try {
                automations = api.automations()
            } catch (_: Exception) {
                // The Automations screen simply shows an empty state on failure.
            }
        }
    }

    fun automationAction(id: String, action: String) {
        viewModelScope.launch {
            adminBusy = true
            try {
                api.automationAction(id, action)
                automations = api.automations()
                if (action == "run") loadRuns(id)
            } catch (e: Exception) {
                message = describe(e)
            } finally {
                adminBusy = false
            }
        }
    }

    fun approveProposal(id: String) {
        automationAction(id, "approve")
        proposals = proposals.filterNot { it.id == id }
    }

    fun rejectProposal(id: String) {
        automationAction(id, "reject")
        proposals = proposals.filterNot { it.id == id }
    }

    fun deleteAutomation(id: String) {
        viewModelScope.launch {
            try {
                api.deleteAutomation(id)
                automations = automations.filterNot { it.id == id }
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun loadRuns(id: String) {
        viewModelScope.launch {
            try {
                automationRuns = automationRuns + (id to api.automationRuns(id))
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    // ------------------------------------------------------------------ administration

    val isAdmin: Boolean
        get() = bootstrap?.user?.role == "admin"

    fun adminUnlock(password: String) {
        if (password.isBlank()) {
            message = "Podaj hasło administratora."
            return
        }
        viewModelScope.launch {
            adminBusy = true
            message = null
            try {
                adminUnlocked = api.adminLogin(password)
                if (adminUnlocked) loadAdmin() else message = "Nieprawidłowe hasło administratora."
            } catch (e: Exception) {
                message = describe(e)
            } finally {
                adminBusy = false
            }
        }
    }

    fun adminLock() {
        viewModelScope.launch {
            runCatching { api.adminLogout() }
            adminUnlocked = false
            enrollment = null
            adminUsersList = emptyList()
            adminDevicesList = emptyList()
        }
    }

    fun loadAdmin() {
        viewModelScope.launch {
            try {
                adminUnlocked = api.adminSession()
                if (!adminUnlocked) return@launch
                enrollment = api.enrollment()
                adminUsersList = api.adminUsers()
                adminDevicesList = api.adminDevices()
            } catch (e: ApiException) {
                if (e.status == 401) adminUnlocked = false else message = describe(e)
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun setRegistration(open: Boolean) {
        viewModelScope.launch {
            try {
                api.setRegistration(open)
                enrollment = api.enrollment()
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun createInvite(ttlHours: Int, label: String, onCode: (String) -> Unit) {
        viewModelScope.launch {
            adminBusy = true
            try {
                val invite: InviteDto = api.createInvite(ttlHours, label)
                enrollment = api.enrollment()
                onCode(invite.code)
            } catch (e: Exception) {
                message = describe(e)
            } finally {
                adminBusy = false
            }
        }
    }

    fun revokeInvite(code: String) {
        viewModelScope.launch {
            try {
                api.revokeInvite(code)
                enrollment = api.enrollment()
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun setUserEnabled(id: String, enabled: Boolean) {
        viewModelScope.launch {
            try {
                api.patchUser(id, enabled)
                adminUsersList = api.adminUsers()
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun revokeAnyDevice(id: String) {
        viewModelScope.launch {
            try {
                api.adminRevokeDevice(id)
                adminDevicesList = api.adminDevices()
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    private fun stageLabel(stage: String, ms: Int): String = when (stage) {
        "context" -> "przygotowuję kontekst (${ms} ms)"
        "routing" -> "wybieram model (${ms} ms)"
        "generating" -> "generuję odpowiedź"
        "skill" -> "narzędzie HYDRA (${ms} ms)"
        "done" -> "gotowe"
        else -> stage
    }

    private fun describe(e: Exception): String = when (e) {
        is ApiException -> when (e.status) {
            400 -> when (e.message) {
                "invalid_or_expired_invite" -> "Kod zaproszenia jest nieprawidłowy lub wygasł."
                "invalid_or_expired_code" -> "Kod parowania jest nieprawidłowy lub wygasł."
                "display_name_required" -> "Podaj nazwę wyświetlaną."
                else -> "Nieprawidłowe dane: ${e.message}"
            }
            401 -> "Serwer odrzucił sesję. Podłącz urządzenie ponownie."
            403 -> when {
                e.message.orEmpty().contains("registration_closed") ->
                    "Administrator wyłączył tworzenie nowych profili."
                e.message.orEmpty().contains("onboarding_requires_code") ->
                    "Zdalne tworzenie profilu wymaga kodu zaproszenia od administratora."
                else -> "Odmowa dostępu: ${e.message}"
            }
            404 -> "Nie znaleziono endpointu HYDRA. Sprawdź adres serwera."
            429 -> "Zbyt wiele prób. Odczekaj kwadrans i spróbuj ponownie."
            in 500..599 -> "Błąd serwera (${e.status}). Spróbuj później."
            else -> "Błąd ${e.status}: ${e.message}"
        }
        is javax.net.ssl.SSLException ->
            "Błąd TLS: ${e.message}. Zaufaj certyfikatowi (odcisk SHA-256) albo użyj adresu https://…ts.net."
        is java.net.UnknownHostException -> "Nie można odnaleźć serwera: ${e.message}"
        is java.net.ConnectException -> "Serwer nie odpowiada pod tym adresem."
        is java.net.SocketTimeoutException -> "Przekroczono czas połączenia z serwerem."
        else -> e.message ?: e.javaClass.simpleName
    }

    companion object {
        /** No hardcoded personal host: the user types their own installation. */
        const val DEFAULT_URL = ""
        private const val KEY_URL = "server_url"
        private const val KEY_PIN = "cert_pin"
        private const val KEY_INSECURE = "tls_insecure"
        private const val KEY_PAIRED = "paired"
        private const val KEY_VOICE_SPEED = "voice_speed"
        private const val KEY_VOICE_PITCH = "voice_pitch"
        private const val KEY_AUTO_SPEAK = "voice_auto_speak"
        private const val KEY_VAD_SILENCE = "voice_vad_silence"
        private const val KEY_TTS_VOICE = "voice_tts_name"
        private const val KEY_VOICE_LENGTH = "voice_length"
        private const val KEY_BARGE = "voice_barge_in"
        private const val KEY_BARGE_SENS = "voice_barge_sens"
    }
}
