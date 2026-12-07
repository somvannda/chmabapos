package com.chmaba.pos.data.analytics

import com.chmaba.pos.data.orders.Session
import com.chmaba.pos.data.plans.ApiClient
import com.google.gson.annotations.SerializedName
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.Header
import retrofit2.http.POST

/**
 * Best-effort first-party telemetry for the native app.
 *
 * The web client already records route views, so a merchant who sets up on a
 * phone disappeared from the "why" panel. This posts the same `page.viewed`
 * event with the web's route keys, through the same collector and registry.
 *
 * Privacy: only a route key and a title key leave the device. No customer,
 * product, price or free text is read. Telemetry failure is swallowed by
 * contract: the till must never fail because analytics did.
 */
object Analytics {
    private val sessionId: String = UUID.randomUUID().toString()
    private val anonymousId: String = UUID.randomUUID().toString()
    private val startedAt: String = isoNow()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val api: TelemetryApi by lazy { TelemetryApi.create() }

    @Volatile
    private var entryRoute: String? = null

    fun trackRoute(routeKey: String) {
        track("page.viewed", routeKey, mapOf("route_key" to routeKey, "title_key" to routeKey))
    }

    fun track(name: String, routeKey: String? = null, props: Map<String, Any> = emptyMap()) {
        if (entryRoute == null) entryRoute = routeKey
        val event = TelemetryEvent(
            id = UUID.randomUUID().toString(),
            name = name,
            occurredAt = isoNow(),
            routeKey = routeKey,
            props = props,
        )
        scope.launch {
            runCatching {
                api.events(
                    authorization = Session.token?.let { "Bearer $it" },
                    body = TelemetryBatch(
                        sentAt = isoNow(),
                        session = TelemetrySession(
                            id = sessionId,
                            anonymousId = anonymousId,
                            startedAt = startedAt,
                            entryRoute = entryRoute,
                            os = "Android ${android.os.Build.VERSION.RELEASE}",
                            locale = Locale.getDefault().toLanguageTag(),
                            timezone = TimeZone.getDefault().id,
                        ),
                        events = listOf(event),
                    ),
                )
            }
        }
    }

    private fun isoNow(): String {
        val format = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US)
        format.timeZone = TimeZone.getTimeZone("UTC")
        return format.format(Date())
    }
}

data class TelemetryBatch(
    @SerializedName("source") val source: String = "android",
    @SerializedName("sent_at") val sentAt: String? = null,
    @SerializedName("session") val session: TelemetrySession,
    @SerializedName("events") val events: List<TelemetryEvent>,
)

data class TelemetrySession(
    @SerializedName("id") val id: String,
    @SerializedName("anonymous_id") val anonymousId: String,
    @SerializedName("started_at") val startedAt: String? = null,
    @SerializedName("entry_route") val entryRoute: String? = null,
    @SerializedName("platform") val platform: String = "android",
    @SerializedName("os") val os: String? = null,
    @SerializedName("device_type") val deviceType: String = "mobile",
    @SerializedName("locale") val locale: String? = null,
    @SerializedName("timezone") val timezone: String? = null,
)

data class TelemetryEvent(
    @SerializedName("id") val id: String,
    @SerializedName("name") val name: String,
    @SerializedName("occurred_at") val occurredAt: String? = null,
    @SerializedName("route_key") val routeKey: String? = null,
    @SerializedName("props") val props: Map<String, Any> = emptyMap(),
)

data class TelemetryAck(
    @SerializedName("accepted") val accepted: Int = 0,
    @SerializedName("dropped") val dropped: Int = 0,
)

interface TelemetryApi {
    @POST("telemetry/events")
    suspend fun events(
        @Header("Authorization") authorization: String?,
        @Body body: TelemetryBatch,
    ): TelemetryAck

    companion object {
        fun create(): TelemetryApi = Retrofit.Builder()
            .baseUrl(ApiClient.BASE_URL)
            .client(ApiClient.http)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(TelemetryApi::class.java)
    }
}
