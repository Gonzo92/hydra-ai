package net.hydra.assistant.vm

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import net.hydra.assistant.data.Api
import net.hydra.assistant.data.ApiException
import net.hydra.assistant.data.BootstrapDto
import net.hydra.assistant.data.BriefingDto
import net.hydra.assistant.data.ConversationDetailDto
import net.hydra.assistant.data.ConversationDto
import net.hydra.assistant.data.DevicesDto
import net.hydra.assistant.data.MessageDto
import net.hydra.assistant.data.OnboardingStatusDto
import net.hydra.assistant.data.RailwayDto
import net.hydra.assistant.data.SecureStore
import net.hydra.assistant.data.SseEvent
import net.hydra.assistant.data.TaskCardDto

enum class Phase { BOOTING, NO_SERVER, NEEDS_ONBOARDING, READY, ERROR }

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
    var message by mutableStateOf<String?>(null)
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

    var railway by mutableStateOf<RailwayDto?>(null)
        private set
    var briefing by mutableStateOf<BriefingDto?>(null)
        private set
    var devices by mutableStateOf<DevicesDto?>(null)
        private set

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
        serverUrl = url.trim().trimEnd('/')
        pin = fingerprint.trim()
        insecure = allowInsecure
        store.put(KEY_URL, serverUrl)
        if (pin.isEmpty()) store.remove(KEY_PIN) else store.put(KEY_PIN, pin)
        store.put(KEY_INSECURE, if (insecure) "1" else "0")
        api.configure(serverUrl, pin, insecure)
        refresh()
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
        phase = Phase.NEEDS_ONBOARDING
        refresh()
    }

    private suspend fun loadBootstrap() {
        try {
            bootstrap = api.bootstrap()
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
        viewModelScope.launch {
            try {
                val detail = api.conversation(id)
                // Defensive: the API already hides internal tool rows, but a
                // cached response or an older build must not leak them either.
                val visible = detail.messages.filter { it.role != "tool" && it.kind != "tool" }
                current = detail.copy(messages = visible)
                detail.conversation.model?.let { if (it.isNotBlank()) selectedModel = it }
            } catch (e: Exception) {
                message = describe(e)
            }
        }
    }

    fun send(text: String) {
        val id = currentId ?: return
        if (text.isBlank() || streaming) return
        val optimistic = current?.messages.orEmpty() + MessageDto(
            id = -System.currentTimeMillis(),
            role = "user",
            content = text.trim(),
        )
        current = current?.copy(messages = optimistic)
        draftAssistant = ""
        streaming = true
        message = null
        identityClaim = false
        taskCards = emptyList()

        streamJob = viewModelScope.launch {
            try {
                api.streamMessage(id, text.trim(), selectedModel) { event ->
                    when (event) {
                        is SseEvent.Chunk -> draftAssistant += event.text
                        is SseEvent.Message -> draftAssistant = event.content
                        is SseEvent.Done -> {
                            lastProvider = listOfNotNull(event.provider, event.model)
                                .filter { it.isNotBlank() }
                                .joinToString(" · ")
                                .ifBlank { null }
                            identityClaim = event.identityClaim
                            taskCards = event.tasks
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
                loadConversations()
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

    private fun describe(e: Exception): String = when (e) {
        is ApiException -> when (e.status) {
            401, 403 -> "Brak dostępu: ${e.message}"
            429 -> "Limit zapytań: ${e.message}"
            else -> "Błąd ${e.status}: ${e.message}"
        }
        else -> e.message ?: e.javaClass.simpleName
    }

    companion object {
        const val DEFAULT_URL = "https://hydra.taild490a1.ts.net"
        private const val KEY_URL = "server_url"
        private const val KEY_PIN = "cert_pin"
        private const val KEY_INSECURE = "tls_insecure"
        private const val KEY_PAIRED = "paired"
    }
}
