package net.hydra.assistant.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager
import kotlinx.serialization.json.JsonElement

class ApiException(val status: Int, message: String) : IOException(message)

/**
 * HTTP client for one HYDRA server. Rebuilt whenever the connection settings
 * change, because TLS policy and the target host are baked into the client.
 */
class Api(private val store: SecureStore) {

    private val json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
        coerceInputValues = true
    }

    var baseUrl: String = ""
        private set
    var pin: String? = null
        private set
    var insecure: Boolean = false
        private set

    private val cookies = PersistentCookieJar(store)

    private var client: OkHttpClient = buildClient()

    fun configure(baseUrl: String, pin: String?, insecure: Boolean) {
        this.baseUrl = baseUrl.trim().trimEnd('/')
        this.pin = pin?.trim()?.takeIf { it.isNotEmpty() }
        this.insecure = insecure
        this.client = buildClient()
    }

    fun describeTls(): String = when {
        insecure -> "TLS: bez weryfikacji (tryb LAN)"
        !pin.isNullOrBlank() -> "TLS: przypięty odcisk"
        else -> "TLS: zaufany systemowo"
    }

    // ------------------------------------------------------------------ plain calls

    suspend fun status(): OnboardingStatusDto = getJson("/assistant/api/onboarding/status")

    suspend fun onboard(displayName: String, code: String): OnboardingResultDto {
        val body = buildJsonObject {
            put("display_name", displayName)
            if (code.isNotBlank()) put("code", code.trim().uppercase())
        }
        return postJson("/assistant/api/onboarding", body)
    }

    suspend fun bootstrap(): BootstrapDto = getJson("/assistant/api/bootstrap")

    /** Read-only host snapshot for the Hub screen (device credential is enough). */
    suspend fun host(): HostDto = getJson("/assistant/api/host")

    suspend fun conversations(query: String = ""): List<ConversationDto> {
        val suffix = if (query.isBlank()) "" else "?q=${java.net.URLEncoder.encode(query, "UTF-8")}"
        return getJson<ConversationListDto>("/assistant/api/conversations$suffix").conversations
    }

    suspend fun createConversation(model: String): ConversationDto =
        postJson("/assistant/api/conversations", buildJsonObject { put("model", model) })

    suspend fun conversation(id: String): ConversationDetailDto =
        getJson("/assistant/api/conversations/$id")

    suspend fun renameConversation(id: String, title: String) {
        patch("/assistant/api/conversations/$id", buildJsonObject { put("title", title) })
    }

    suspend fun deleteConversation(id: String) {
        send(Request.Builder().url(url("/assistant/api/conversations/$id")).delete().build())
    }

    suspend fun preferences(): JsonObject =
        getJson<PreferencesDto>("/assistant/api/preferences").preferences

    suspend fun putPreferences(values: Map<String, JsonElement>) {
        val body = buildJsonObject { values.forEach { (k, v) -> put(k, v) } }
        sendJson("PUT", "/assistant/api/preferences", body)
    }

    suspend fun devices(): DevicesDto = getJson("/assistant/api/devices")

    suspend fun pairCode(): PairCodeDto = postJson("/assistant/api/devices/pair-code", buildJsonObject { })

    suspend fun revokeDevice(id: String) {
        send(Request.Builder().url(url("/assistant/api/devices/$id")).delete().build())
    }

    suspend fun briefing(): BriefingDto = getJson("/assistant/api/briefing")

    /** Frozen morning snapshot for the home-screen widget; never hits PLK. */
    suspend fun briefingWidget(): WidgetSnapshotDto = getJson("/assistant/api/briefing/widget")

    suspend fun railway(): RailwayDto = getJson("/assistant/api/skills/railway/departures?count=2")

    suspend fun limits(): JsonObject = getJson("/assistant/api/limits")

    suspend fun pendingNotifications(): List<PushNotificationDto> =
        getJson<PendingNotificationsDto>("/assistant/api/notifications/pending").notifications

    suspend fun markDelivered(id: Long) {
        sendJson("POST", "/assistant/api/notifications/$id/delivered", buildJsonObject { })
    }

    suspend fun markAcknowledged(id: Long) {
        sendJson("POST", "/assistant/api/notifications/$id/ack", buildJsonObject { })
    }

    suspend fun notificationHistory(limit: Int = 30): List<AppNotificationDto> =
        getJson<NotificationHistoryDto>("/assistant/api/notifications?limit=$limit").notifications

    suspend fun nextAutomation(): NextAutomation? =
        getJson<NextAutomationDto>("/assistant/api/automations/next").next

    suspend fun taskStatus(id: String): JsonObject = getJson("/assistant/api/tasks/$id")

    suspend fun taskAction(id: String, action: String) {
        sendJson("POST", "/assistant/api/tasks/$id/$action", buildJsonObject { })
    }

    // -------------------------------------------------------------- automations

    suspend fun automations(): List<AutomationDto> =
        getJson<AutomationsDto>("/assistant/api/automations").automations

    suspend fun automationRuns(id: String): List<AutomationRunDto> =
        getJson<AutomationRunsDto>("/assistant/api/automations/$id/runs").runs

    suspend fun automationAction(id: String, action: String) {
        sendJson("POST", "/assistant/api/automations/$id/$action", buildJsonObject { })
    }

    suspend fun deleteAutomation(id: String) {
        send(Request.Builder().url(url("/assistant/api/automations/$id")).delete().build())
    }

    // -------------------------------------------------------------- administration
    // The admin API always needs the password session, never a device credential.

    suspend fun adminLogin(password: String): Boolean {
        val body = buildJsonObject { put("password", password) }
        val request = Request.Builder()
            .url(url("/admin/api/login"))
            .post(body.toString().toRequestBody(JSON_MEDIA))
            .build()
        return withContext(Dispatchers.IO) {
            client.newCall(request).execute().use { response -> response.isSuccessful }
        }
    }

    suspend fun adminSession(): Boolean = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(url("/admin/api/session")).get().build()
        client.newCall(request).execute().use { it.isSuccessful }
    }

    suspend fun adminLogout() {
        sendJson("POST", "/admin/api/logout", buildJsonObject { })
    }

    suspend fun enrollment(): EnrollmentDto = getJson("/assistant/api/admin/enrollment")

    suspend fun setRegistration(open: Boolean) {
        sendJson("PUT", "/assistant/api/admin/enrollment", buildJsonObject { put("registration_open", open) })
    }

    suspend fun createInvite(ttlHours: Int, label: String): InviteDto {
        val body = buildJsonObject {
            put("ttl_hours", ttlHours)
            if (label.isNotBlank()) put("label", label)
        }
        val response = sendForBody("POST", "/assistant/api/admin/enrollment/invites", body)
        return json.decodeFromString<InviteDto>(response)
    }

    suspend fun revokeInvite(code: String) {
        send(Request.Builder()
            .url(url("/assistant/api/admin/enrollment/invites/$code"))
            .delete().build())
    }

    suspend fun adminUsers(): List<AdminUserDto> =
        getJson<AdminUsersDto>("/assistant/api/users").users

    suspend fun patchUser(id: String, enabled: Boolean) {
        sendJson("PATCH", "/assistant/api/users/$id", buildJsonObject { put("enabled", enabled) })
    }

    suspend fun adminDevices(): List<AdminDeviceDto> =
        getJson<AdminDevicesDto>("/assistant/api/admin/devices").devices

    suspend fun adminRevokeDevice(id: String) {
        send(Request.Builder()
            .url(url("/assistant/api/admin/devices/$id"))
            .delete().build())
    }

    private suspend fun sendForBody(method: String, path: String, body: JsonObject): String =
        withContext(Dispatchers.IO) {
            val request = Request.Builder()
                .url(url(path))
                .method(method, body.toString().toRequestBody(JSON_MEDIA))
                .build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) throw apiError(response)
                response.body?.string().orEmpty()
            }
        }

    // ------------------------------------------------------------------ streaming chat

    suspend fun uploadMedia(bytes: ByteArray, mime: String, name: String = "image"): MediaUploadDto =
        withContext(Dispatchers.IO) {
            val fileBody = bytes.toRequestBody(mime.toMediaType())
            val body = MultipartBody.Builder().setType(MultipartBody.FORM)
                .addFormDataPart("file", name, fileBody)
                .build()
            val request = Request.Builder().url(url("/assistant/api/media")).post(body).build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) throw apiError(response)
                json.decodeFromString<MediaUploadDto>(response.body?.string().orEmpty())
            }
        }

    suspend fun transcribe(bytes: ByteArray, mime: String, language: String?): SttResultDto =
        withContext(Dispatchers.IO) {
            val body = MultipartBody.Builder().setType(MultipartBody.FORM)
                .addFormDataPart("file", "speech.m4a", bytes.toRequestBody(mime.toMediaType()))
                .build()
            val suffix = if (language.isNullOrBlank()) "" else "?language=$language"
            val request = Request.Builder()
                .url(url("/assistant/api/stt$suffix"))
                .post(body)
                .build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) throw apiError(response)
                json.decodeFromString<SttResultDto>(response.body?.string().orEmpty())
            }
        }

    suspend fun mediaBytes(mediaId: String): ByteArray = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(url("/assistant/api/media/$mediaId")).get().build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw apiError(response)
            response.body?.bytes() ?: ByteArray(0)
        }
    }

    suspend fun streamMessage(
        conversationId: String,
        text: String,
        model: String,
        attachments: List<String> = emptyList(),
        voice: Boolean = false,
        onEvent: (SseEvent) -> Unit,
    ) = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            put("content", text)
            put("model", model)
            put("stream", true)
            if (voice) put("voice", true)
            if (attachments.isNotEmpty()) {
                put("attachments", JsonArray(attachments.map { JsonPrimitive(it) }))
            }
        }.toString()
        val request = Request.Builder()
            .url(url("/assistant/api/conversations/$conversationId/messages"))
            .post(body.toRequestBody(JSON_MEDIA))
            .build()
        val call = client.newCall(request)
        activeCall = call
        try {
            call.execute().use { response ->
                if (!response.isSuccessful) throw apiError(response)
                val source = response.body?.source() ?: throw ApiException(response.code, "empty body")
                while (currentCoroutineContext().isActive) {
                    val line = source.readUtf8Line() ?: break
                    if (!line.startsWith("data:")) continue
                    val payload = line.removePrefix("data:").trim()
                    if (payload.isEmpty() || payload == "[DONE]") continue
                    onEvent(parseEvent(payload))
                }
            }
        } finally {
            activeCall = null
        }
    }

    fun cancelStream() {
        activeCall?.cancel()
        activeCall = null
    }

    private var activeCall: okhttp3.Call? = null

    private fun parseEvent(payload: String): SseEvent = try {
        val obj = json.parseToJsonElement(payload).jsonObject
        when (obj["type"]?.jsonPrimitive?.contentOrNull) {
            "stage" -> SseEvent.Stage(
                stage = obj["stage"]?.jsonPrimitive?.contentOrNull.orEmpty(),
                ms = obj["ms"]?.jsonPrimitive?.intOrNull ?: 0,
            )
            "chunk" -> SseEvent.Chunk(obj["text"]?.jsonPrimitive?.contentOrNull.orEmpty())
            "message" -> SseEvent.Message(obj["content"]?.jsonPrimitive?.contentOrNull.orEmpty())
            "done" -> SseEvent.Done(
                provider = obj["provider"]?.jsonPrimitive?.contentOrNull,
                model = obj["model"]?.jsonPrimitive?.contentOrNull,
                tokens = obj["tokens"]?.jsonPrimitive?.intOrNull,
                messageId = obj["message_id"]?.jsonPrimitive?.intOrNull?.toLong(),
                content = obj["content"]?.jsonPrimitive?.contentOrNull,
                tasks = parseTasks(obj["tasks"]),
                automations = parseProposals(obj["automations"]),
                identityClaim = obj["identity_claim"]?.jsonPrimitive?.contentOrNull == "true" ||
                    obj["identity_claim"]?.jsonPrimitive?.intOrNull == 1,
            )
            "error" -> SseEvent.Failure(errorText(obj["error"]))
            else -> SseEvent.Chunk("")
        }
    } catch (_: Exception) {
        SseEvent.Chunk("")
    }


    private fun parseProposals(element: JsonElement?): List<AutomationProposalDto> {
        val array = element as? JsonArray ?: return emptyList()
        return array.mapNotNull { item ->
            val o = item as? JsonObject ?: return@mapNotNull null
            val id = o["id"]?.jsonPrimitive?.contentOrNull ?: return@mapNotNull null
            AutomationProposalDto(
                id = id,
                name = o["name"]?.jsonPrimitive?.contentOrNull ?: "Automatyzacja",
                trigger = o["trigger"]?.jsonPrimitive?.contentOrNull,
                skill = o["skill"]?.jsonPrimitive?.contentOrNull,
                status = o["status"]?.jsonPrimitive?.contentOrNull ?: "proposed",
            )
        }
    }

    private fun parseTasks(element: JsonElement?): List<TaskCardDto> {
        val array = element as? JsonArray ?: return emptyList()
        return array.mapNotNull { item ->
            val o = item as? JsonObject ?: return@mapNotNull null
            val id = o["id"]?.jsonPrimitive?.contentOrNull ?: return@mapNotNull null
            TaskCardDto(
                id = id,
                title = o["title"]?.jsonPrimitive?.contentOrNull ?: "Zadanie",
                status = o["status"]?.jsonPrimitive?.contentOrNull ?: "queued",
            )
        }
    }

    private fun errorText(element: JsonElement?): String {
        val el = element ?: return "Nieznany błąd"
        return when (el) {
            is JsonPrimitive -> el.contentOrNull ?: "Nieznany błąd"
            is JsonObject -> el["detail"]?.jsonPrimitive?.contentOrNull
                ?: el["error"]?.jsonPrimitive?.contentOrNull
                ?: el.toString()
            is JsonArray -> el.joinToString(", ") { errorText(it) }
        }
    }

    // ------------------------------------------------------------------ plumbing

    private fun url(path: String): String = baseUrl.trimEnd('/') + path

    private suspend inline fun <reified T> getJson(path: String): T = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(url(path)).get().build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw apiError(response)
            json.decodeFromString<T>(response.body?.string().orEmpty())
        }
    }

    private suspend inline fun <reified T> postJson(path: String, body: JsonObject): T =
        withContext(Dispatchers.IO) {
            val request = Request.Builder()
                .url(url(path))
                .post(body.toString().toRequestBody(JSON_MEDIA))
                .build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) throw apiError(response)
                json.decodeFromString<T>(response.body?.string().orEmpty())
            }
        }

    private suspend fun patch(path: String, body: JsonObject) = sendJson("PATCH", path, body)

    private suspend fun sendJson(method: String, path: String, body: JsonObject) =
        withContext(Dispatchers.IO) {
            val request = Request.Builder()
                .url(url(path))
                .method(method, body.toString().toRequestBody(JSON_MEDIA))
                .build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) throw apiError(response)
            }
        }

    private suspend fun send(request: Request) = withContext(Dispatchers.IO) {
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw apiError(response)
        }
    }

    private fun apiError(response: Response): ApiException {
        val raw = try {
            response.body?.string().orEmpty()
        } catch (_: Exception) {
            ""
        }
        val detail = try {
            errorText(json.parseToJsonElement(raw).jsonObject["detail"])
        } catch (_: Exception) {
            raw.take(200)
        }
        return ApiException(response.code, detail.ifBlank { "HTTP ${response.code}" })
    }

    private fun buildClient(): OkHttpClient {
        val builder = OkHttpClient.Builder()
            .cookieJar(cookies)
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(180, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)
        val policy = TlsPolicy(pin, insecure)
        if (policy.custom) {
            builder.sslSocketFactory(policy.context.socketFactory, policy.manager)
            builder.hostnameVerifier { _, _ -> true }
        }
        return builder.build()
    }

    private companion object {
        val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()
    }
}

/** Pins the leaf certificate fingerprint, or (explicitly) skips verification. */
private class TlsPolicy(pin: String?, insecure: Boolean) {

    val custom = insecure || !pin.isNullOrBlank()
    val manager = PinningTrustManager(pin, insecure)
    val context: SSLContext = SSLContext.getInstance("TLS").apply {
        init(null, arrayOf(manager), java.security.SecureRandom())
    }
}

private class PinningTrustManager(
    private val pin: String?,
    private val insecure: Boolean,
) : X509TrustManager {

    private val system: X509TrustManager = run {
        val factory = javax.net.ssl.TrustManagerFactory
            .getInstance(javax.net.ssl.TrustManagerFactory.getDefaultAlgorithm())
        factory.init(null as java.security.KeyStore?)
        factory.trustManagers.filterIsInstance<X509TrustManager>().first()
    }

    override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) =
        system.checkClientTrusted(chain, authType)

    override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
        if (insecure) return
        if (pin.isNullOrBlank()) {
            system.checkServerTrusted(chain, authType)
            return
        }
        val actual = fingerprint(chain.first())
        if (!actual.equals(normalize(pin), ignoreCase = true)) {
            throw CertificateException("Odcisk certyfikatu nie zgadza się z przypiętym")
        }
    }

    override fun getAcceptedIssuers(): Array<X509Certificate> = system.acceptedIssuers

    private fun fingerprint(cert: X509Certificate): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(cert.encoded)
        return digest.joinToString(":") { "%02X".format(it) }
    }

    private fun normalize(value: String): String =
        value.replace("sha256/", "", ignoreCase = true)
            .replace(" ", "")
            .trim()
            .uppercase()
}

/** Keeps the HttpOnly session/device cookies across app restarts. */
private class PersistentCookieJar(private val store: SecureStore) : CookieJar {

    private val memory = mutableMapOf<String, Cookie>()

    init {
        runCatching {
            store.get(KEY).orEmpty()
                .split(";;")
                .filter { it.isNotBlank() }
                .forEach { line ->
                    val parts = line.split("|")
                    if (parts.size == 4) {
                        val cookie = Cookie.Builder()
                            .name(parts[0])
                            .value(parts[1])
                            .domain(parts[2])
                            .path(parts[3])
                            .build()
                        memory[cookie.name] = cookie
                    }
                }
        }
    }

    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
        if (cookies.isEmpty()) return
        cookies.forEach { memory[it.name] = it }
        persist()
    }

    override fun loadForRequest(url: HttpUrl): List<Cookie> =
        memory.values.filter { it.matches(url) || it.domain == url.host }

    private fun persist() {
        val encoded = memory.values.joinToString(";;") { "${it.name}|${it.value}|${it.domain}|${it.path}" }
        store.put(KEY, encoded)
    }

    private companion object {
        const val KEY = "cookies"
    }
}
