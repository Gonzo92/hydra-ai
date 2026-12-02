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
data class SttResultDto(
    val text: String = "",
    val provider: String? = null,
    val model: String? = null,
    val language: String? = null,
    @SerialName("duration_ms") val durationMs: Int? = null,
)

@Serializable
data class MediaAttachmentDto(
    val id: String = "",
    val mime: String = "",
    val width: Int? = null,
    val height: Int? = null,
    val url: String? = null,
)

@Serializable
data class MediaUploadDto(
    val id: String = "",
    val mime: String = "",
    val width: Int? = null,
    val height: Int? = null,
    val reused: Boolean = false,
)

@Serializable
data class MessageMetaDto(
    val attachments: List<MediaAttachmentDto> = emptyList(),
)

@Serializable
data class MessageDto(
    val id: Long = 0,
    val role: String = "assistant",
    val content: String = "",
    val model: String? = null,
    val provider: String? = null,
    val tokens: Int? = null,
    val kind: String? = null,
    val meta: MessageMetaDto? = null,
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

// ------------------------------------------------------------------ automation

@Serializable
data class AutomationDto(
    val id: String = "",
    val name: String = "",
    val objective: String? = null,
    val status: String = "active",
    val enabled: Boolean = false,
    val skill: String? = null,
    @SerialName("trigger_text") val triggerText: String = "",
    @SerialName("next_run_at") val nextRunAt: String? = null,
    @SerialName("last_run_at") val lastRunAt: String? = null,
    @SerialName("last_status") val lastStatus: String? = null,
)

@Serializable
data class AutomationsDto(val automations: List<AutomationDto> = emptyList())

@Serializable
data class AutomationRunDto(
    val id: Long = 0,
    val status: String = "",
    val summary: String? = null,
    @SerialName("started_at") val startedAt: String? = null,
    @SerialName("finished_at") val finishedAt: String? = null,
)

@Serializable
data class AutomationRunsDto(val runs: List<AutomationRunDto> = emptyList())

/** A proposal the assistant made in chat; it does nothing until approved. */
@Serializable
data class AutomationProposalDto(
    val id: String = "",
    val name: String = "",
    val trigger: String? = null,
    val skill: String? = null,
    val status: String = "proposed",
)

// ------------------------------------------------------------------ admin

@Serializable
data class AdminUserDto(
    val id: String = "",
    val username: String = "",
    @SerialName("display_name") val displayName: String? = null,
    val role: String = "user",
    val enabled: Boolean = true,
    val conversations: Int = 0,
    val memories: Int = 0,
    val tasks: Int = 0,
)

@Serializable
data class AdminUsersDto(val users: List<AdminUserDto> = emptyList())

@Serializable
data class AdminDeviceDto(
    val id: String = "",
    val label: String? = null,
    @SerialName("last_seen") val lastSeen: String? = null,
    val revoked: Boolean = false,
    val username: String = "",
    @SerialName("display_name") val displayName: String? = null,
    val role: String = "user",
)

@Serializable
data class AdminDevicesDto(val devices: List<AdminDeviceDto> = emptyList())

@Serializable
data class InviteDto(
    val code: String = "",
    val label: String? = null,
    @SerialName("expires_at") val expiresAt: String? = null,
    @SerialName("used_at") val usedAt: String? = null,
    val expired: Boolean = false,
)

@Serializable
data class EnrollmentDto(
    @SerialName("registration_open") val registrationOpen: Boolean = true,
    @SerialName("lan_enrollment_enabled") val lanEnabled: Boolean = true,
    val invites: List<InviteDto> = emptyList(),
)

/** A created background task, rendered as a card instead of a raw UUID. */
@Serializable
data class TaskCardDto(
    val id: String = "",
    val title: String = "",
    val status: String = "queued",
)

/** One parsed server-sent event from the chat stream. */
sealed interface SseEvent {
    data class Stage(val stage: String, val ms: Int) : SseEvent
    data class Chunk(val text: String) : SseEvent
    data class Message(val content: String) : SseEvent
    data class Done(
        val provider: String?,
        val model: String?,
        val tokens: Int?,
        val messageId: Long?,
        val content: String?,
        val tasks: List<TaskCardDto>,
        val automations: List<AutomationProposalDto>,
        val identityClaim: Boolean,
    ) : SseEvent

    data class Failure(val error: String) : SseEvent
}

@Serializable
data class PushNotificationDto(
    val id: Long = 0,
    val kind: String = "task_completed",
    val title: String = "",
    val body: String = "",
    val url: String? = null,
    val ref: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
)

@Serializable
data class PendingNotificationsDto(
    val notifications: List<PushNotificationDto> = emptyList(),
    val count: Int = 0,
)

@Serializable
data class NextAutomationDto(val next: NextAutomation? = null)

@Serializable
data class NextAutomation(
    val id: String = "",
    val name: String = "",
    val skill: String? = null,
    val at: String? = null,
)

@Serializable
data class AppNotificationDto(
    val id: Long = 0,
    val kind: String = "",
    val title: String = "",
    val body: String = "",
    val url: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("read_at") val readAt: String? = null,
    @SerialName("delivered_at") val deliveredAt: String? = null,
    @SerialName("acknowledged_at") val acknowledgedAt: String? = null,
)

@Serializable
data class NotificationHistoryDto(
    val notifications: List<AppNotificationDto> = emptyList(),
    val unread: Int = 0,
)

@Serializable
data class WidgetWindowDto(
    val start: String = "",
    val end: String = "",
)

@Serializable
data class WidgetTrainDto(
    val time: String = "",
    val destination: String? = null,
    val route: String? = null,
    val train: String? = null,
    val platform: String? = null,
    @SerialName("delay_minutes") val delayMinutes: Int = 0,
    val cancelled: Boolean = false,
)

@Serializable
data class WidgetSnapshotDto(
    val available: Boolean = false,
    val reason: String? = null,
    val date: String? = null,
    val window: WidgetWindowDto? = null,
    val trains: List<WidgetTrainDto> = emptyList(),
    @SerialName("generated_at") val generatedAt: String? = null,
    @SerialName("fetched_at") val fetchedAt: String? = null,
    @SerialName("age_seconds") val ageSeconds: Long? = null,
    @SerialName("plk_calls") val plkCalls: Int = 0,
)

// --------------------------------------------------------------------- Hub

@Serializable
data class HostServiceDto(
    val ok: Boolean = false,
    val message: String? = null,
    val version: String? = null,
    val error: String? = null,
    @SerialName("eligible_models") val eligibleModels: Int = 0,
)

@Serializable
data class HostHealthDto(
    val database: HostServiceDto = HostServiceDto(),
    val gateway: HostServiceDto = HostServiceDto(),
)

@Serializable
data class HostDeviceDto(
    val id: String? = null,
    val label: String? = null,
    @SerialName("last_seen") val lastSeen: String? = null,
)

@Serializable
data class HostSystemDto(
    @SerialName("cpu_percent") val cpuPercent: Double? = null,
    @SerialName("cpu_count") val cpuCount: Int? = null,
    @SerialName("memory_percent") val memoryPercent: Double? = null,
    @SerialName("memory_total_kb") val memoryTotalKb: Long? = null,
    @SerialName("memory_used_kb") val memoryUsedKb: Long? = null,
    @SerialName("disk_total_gb") val diskTotalGb: Double? = null,
    @SerialName("disk_free_gb") val diskFreeGb: Double? = null,
    @SerialName("disk_percent") val diskPercent: Double? = null,
    @SerialName("temperature_c") val temperatureC: Double? = null,
)

@Serializable
data class HostDto(
    @SerialName("generated_at") val generatedAt: String? = null,
    val version: String? = null,
    @SerialName("uptime_seconds") val uptimeSeconds: Long? = null,
    val health: HostHealthDto = HostHealthDto(),
    @SerialName("requests_today") val requestsToday: Int = 0,
    @SerialName("failures_today") val failuresToday: Int = 0,
    @SerialName("avg_latency_ms") val avgLatencyMs: Double? = null,
    @SerialName("queued_tasks") val queuedTasks: Int = 0,
    @SerialName("running_tasks") val runningTasks: Int = 0,
    @SerialName("devices_total") val devicesTotal: Int = 0,
    @SerialName("this_device") val thisDevice: HostDeviceDto = HostDeviceDto(),
    val system: HostSystemDto = HostSystemDto(),
)