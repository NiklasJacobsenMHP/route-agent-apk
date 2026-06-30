package com.routenavigator.aaos.data.api

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import javax.inject.Inject
import javax.inject.Named
import javax.inject.Singleton

/**
 * Service for communicating with the AWS-hosted Route Shaping Agent.
 *
 * All requests are plain HTTPS POST (no auth). Responses may be either
 * JSON or SSE format, detected by Content-Type header.
 */
interface AgentApiService {
    suspend fun requestRoute(request: RouteRequest): Result<RouteResponse>
    suspend fun searchPlaces(query: String, at: String?, limit: Int = 5): Result<List<PlaceSuggestion>>
}

@Singleton
class AgentApiServiceImpl @Inject constructor(
    private val client: OkHttpClient,
    private val json: Json,
    @Named("agentEndpoint") private val endpointUrl: String
) : AgentApiService {

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    override suspend fun requestRoute(request: RouteRequest): Result<RouteResponse> =
        withContext(Dispatchers.IO) {
            try {
                val body = json.encodeToString(request).toRequestBody(jsonMediaType)
                val httpRequest = Request.Builder()
                    .url(endpointUrl)
                    .post(body)
                    .header("Content-Type", "application/json")
                    .header("Accept", "application/json, text/event-stream")
                    .build()

                val response = client.newCall(httpRequest).execute()
                val responseBody = response.body?.string()
                    ?: return@withContext Result.failure(
                        RouteException(RouteErrorType.SERVER_ERROR, "Empty response body")
                    )

                if (!response.isSuccessful) {
                    return@withContext Result.failure(mapHttpError(response.code, responseBody))
                }

                val contentType = response.header("Content-Type") ?: "application/json"
                val routeResponse = SSEParser.parse(responseBody, contentType, json)
                Result.success(routeResponse)
            } catch (e: RouteException) {
                Result.failure(e)
            } catch (e: ParseException) {
                Result.failure(RouteException(RouteErrorType.SERVER_ERROR, "Failed to parse response: ${e.message}"))
            } catch (e: java.net.SocketTimeoutException) {
                Result.failure(RouteException(RouteErrorType.NETWORK_ERROR, "Request timed out"))
            } catch (e: java.io.IOException) {
                Result.failure(RouteException(RouteErrorType.NETWORK_ERROR, "Network error: ${e.message}"))
            } catch (e: Exception) {
                Result.failure(RouteException(RouteErrorType.SERVER_ERROR, "Unexpected error: ${e.message}"))
            }
        }

    override suspend fun searchPlaces(query: String, at: String?, limit: Int): Result<List<PlaceSuggestion>> =
        withContext(Dispatchers.IO) {
            try {
                val request = AutosuggestRequest(
                    op = "autosuggest",
                    q = query,
                    at = at,
                    limit = limit
                )
                val body = json.encodeToString(request).toRequestBody(jsonMediaType)
                val httpRequest = Request.Builder()
                    .url(endpointUrl)
                    .post(body)
                    .header("Content-Type", "application/json")
                    .header("Accept", "application/json, text/event-stream")
                    .build()

                val response = client.newCall(httpRequest).execute()
                val responseBody = response.body?.string()
                    ?: return@withContext Result.success(emptyList())

                if (!response.isSuccessful) {
                    return@withContext Result.success(emptyList())
                }

                val contentType = response.header("Content-Type") ?: "application/json"
                val autosuggestResponse = SSEParser.parseAutosuggest(responseBody, contentType, json)
                val suggestions = autosuggestResponse.items.map { it.toDomain() }
                Result.success(suggestions)
            } catch (e: Exception) {
                // Return empty list on any failure (as per spec)
                Result.success(emptyList())
            }
        }

    @Suppress("UNUSED_PARAMETER")
    private fun mapHttpError(code: Int, body: String): RouteException {
        return when (code) {
            400 -> RouteException(RouteErrorType.INVALID_INPUT, "Invalid request")
            404 -> RouteException(RouteErrorType.NO_ROUTE_FOUND, "No route found")
            in 500..599 -> RouteException(RouteErrorType.SERVER_ERROR, "Server error ($code)")
            else -> RouteException(RouteErrorType.NETWORK_ERROR, "HTTP error $code")
        }
    }
}

// ─── Extension mapping functions ──────────────────────────────────────────────

private fun PlaceSuggestionData.toDomain(): PlaceSuggestion = PlaceSuggestion(
    id = id,
    title = title,
    address = address,
    position = position?.let { LatLng(it.lat, it.lng) }
)
