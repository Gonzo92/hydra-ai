package net.hydra.assistant.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable
data class UserDto(
    val username: String = "",
    val role: String = "user",
    @SerialName("display_name") val displayName: String? = null,
)

@Serializable
data class BootstrapDto(
    val user: UserDto? = null,
    @SerialName("memory_enabled") val memoryEnabled: Boolean = true,
    @SerialName("auto_extract") val autoExtract: Boolean = true,
    val conversations: Int = 0,
    @SerialName("requests_today") val requestsToday: Int = 0,
    @SerialName("daily_request_cap") val dailyRequestCap: Int? = null,
    val models: List<String> = emptyList(),
    val aliases: List<String> = emptyList(),
    val tools: List<String> = emptyList(),
    @SerialName("server_time") val serverTime: String? = null,
)

@Serializable
data class ConversationDto(
    val id: String = "",
    val title: String = "",
    @SerialName("updated_at") val updatedAt: String? = null,
    val pinned: Boolean = false,
    val archived: Boolean = false,
    val model: String? = null,
    val temporary: Boolean = false,
    @SerialName("message_count") val messageCount: Int = 0,
)

@Serializable
data class ConversationListDto(val conversations: List<ConversationDto> = emptyList())

@Serializable
data class MessageDto(
    val id: Long = 0,
    val role: String = "assistant",
    val content: String = "",
    val model: String? = null,
    val provider: String? = null,
    val tokens: Int? = null,
    val kind: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
)

@Serializable
data class ConversationDetailDto(
    val conversation: ConversationDto = ConversationDto(),
    val messages: List<MessageDto> = emptyList(),
)

@Serializable
data class ServerApiDto(
    val name: String = "",
    val version: Int = 0,
    val features: List<String> = emptyList(),
)

@Serializable
data class OnboardingStatusDto(
    @SerialName("needs_onboarding") val needsOnboarding: Boolean = true,
    @SerialName("enrollment_allowed") val enrollmentAllowed: Boolean = false,
    @SerialName("registration_open") val registrationOpen: Boolean = true,
    @SerialName("onboard_lan_enabled") val onboardLanEnabled: Boolean = true,
    val api: ServerApiDto? = null,
    @SerialName("server_time") val serverTime: String? = null,
    val role: String? = null,
) {
    val compatible: Boolean
        get() = api?.name == "hydra" && (api?.version ?: 0) >= MIN_API_VERSION

    companion object {
        /** Oldest API contract this build understands. */
        const val MIN_API_VERSION = 2
    }
}

@Serializable
data class OnboardingResultDto(
    val ok: Boolean = false,
    val user: UserDto? = null,
    @SerialName("device_id") val deviceId: String? = null,
)

@Serializable
data class DeviceDto(
    val id: String = "",
    val label: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("last_seen") val lastSeen: String? = null,
    val revoked: Boolean = false,
)

@Serializable
data class DevicesDto(
    val devices: List<DeviceDto> = emptyList(),
    @SerialName("current_via") val currentVia: String? = null,
)

@Serializable
data class PairCodeDto(
    val code: String = "",
    @SerialName("expires_in_minutes") val expiresInMinutes: Int = 10,
)

@Serializable
data class DepartureDto(
    val train: String? = null,
    val carrier: String? = null,
    @SerialName("planned_departure") val plannedDeparture: String? = null,
    @SerialName("expected_departure") val expectedDeparture: String? = null,
    @SerialName("planned_arrival") val plannedArrival: String? = null,
    @SerialName("expected_arrival") val expectedArrival: String? = null,
    @SerialName("delay_minutes") val delayMinutes: Int? = null,
    val cancelled: Boolean = false,
    val platform: String? = null,
    @SerialName("minutes_until") val minutesUntil: Int? = null,
    val realtime: Boolean = false,
)

@Serializable
data class RailwayDto(
    val available: Boolean = false,
    val route: String? = null,
    val from: String? = null,
    val to: String? = null,
    val departures: List<DepartureDto> = emptyList(),
    val source: String? = null,
    val reason: String? = null,
    @SerialName("generated_at") val generatedAt: String? = null,
)

@Serializable
data class BriefingRouteDto(
    val index: Int = 0,
    val label: String = "",
    @SerialName("walk_minutes") val walkMinutes: Int? = null,
    val data: RailwayDto = RailwayDto(),
)

@Serializable
data class BriefingDto(val routes: List<BriefingRouteDto> = emptyList())

@Serializable
data class PreferencesDto(val preferences: JsonObject = JsonObject(emptyMap()))

/** A created background task, rendered as a card instead of a raw UUID. */
@Serializable
data class TaskCardDto(
    val id: String = "",
    val title: String = "",
    val status: String = "queued",
)

/** One parsed server-sent event from the chat stream. */
sealed interface SseEvent {
    data class Chunk(val text: String) : SseEvent
    data class Message(val content: String) : SseEvent
    data class Done(
        val provider: String?,
        val model: String?,
        val tokens: Int?,
        val messageId: Long?,
        val content: String?,
        val tasks: List<TaskCardDto>,
        val identityClaim: Boolean,
    ) : SseEvent

    data class Failure(val error: String) : SseEvent
}
