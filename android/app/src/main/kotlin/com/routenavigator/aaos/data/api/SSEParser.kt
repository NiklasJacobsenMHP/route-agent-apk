package com.routenavigator.aaos.data.api

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonPrimitive

/**
 * Parses Server-Sent Events (SSE) responses from the Route Shaping Agent.
 *
 * The agent may return responses in two formats:
 * 1. Plain JSON (Content-Type: application/json)
 * 2. SSE stream (Content-Type: text/event-stream) with `data:` lines
 *
 * SSE responses may be double-encoded: the `data:` payload is a JSON string
 * containing another JSON string that must be parsed twice.
 */
object SSEParser {

    /**
     * Parse a raw response body into a RouteResponse.
     *
     * @param rawText The raw response body text
     * @param contentType The Content-Type header value
     * @param json The Json serializer instance
     * @return Parsed RouteResponse
     * @throws ParseException if no valid JSON can be extracted
     */
    fun parse(rawText: String, contentType: String, json: Json): RouteResponse {
        val rawJson = when {
            contentType.contains("text/event-stream") -> extractLastSSEData(rawText)
            contentType.contains("application/json") -> rawText
            else -> tryExtractJson(rawText)
        }

        // Handle double-encoded JSON: first parse may yield a string
        var parsed: JsonElement = json.decodeFromString(JsonElement.serializer(), rawJson)
        if (parsed is JsonPrimitive && parsed.isString) {
            parsed = json.decodeFromString(JsonElement.serializer(), parsed.jsonPrimitive.content)
        }

        return json.decodeFromJsonElement(RouteResponse.serializer(), parsed)
    }

    /**
     * Parse an autosuggest response.
     *
     * @param rawText The raw response body text
     * @param contentType The Content-Type header value
     * @param json The Json serializer instance
     * @return Parsed AutosuggestResponse
     * @throws ParseException if no valid JSON can be extracted
     */
    fun parseAutosuggest(rawText: String, contentType: String, json: Json): AutosuggestResponse {
        val rawJson = when {
            contentType.contains("text/event-stream") -> extractLastSSEData(rawText)
            contentType.contains("application/json") -> rawText
            else -> tryExtractJson(rawText)
        }

        var parsed: JsonElement = json.decodeFromString(JsonElement.serializer(), rawJson)
        if (parsed is JsonPrimitive && parsed.isString) {
            parsed = json.decodeFromString(JsonElement.serializer(), parsed.jsonPrimitive.content)
        }

        return json.decodeFromJsonElement(AutosuggestResponse.serializer(), parsed)
    }

    /**
     * Extract the last `data:` line from an SSE stream.
     * The agent streams chunks; the last `data:` line contains the final complete response.
     */
    private fun extractLastSSEData(text: String): String {
        var lastData = ""
        for (line in text.lines()) {
            if (line.startsWith("data: ")) {
                lastData = line.removePrefix("data: ")
            } else if (line.startsWith("data:")) {
                lastData = line.removePrefix("data:")
            }
        }
        if (lastData.isBlank()) {
            throw ParseException("No valid data: lines found in SSE response")
        }
        return lastData.trim()
    }

    /**
     * Attempt to extract JSON from an unknown format response.
     * Falls back to treating the entire body as JSON.
     */
    private fun tryExtractJson(text: String): String {
        // Try SSE extraction first
        val sseAttempt = text.lines().lastOrNull { it.startsWith("data:") }
        if (sseAttempt != null) {
            return sseAttempt.removePrefix("data:").trim()
        }
        // Assume raw JSON
        return text
    }
}

class ParseException(message: String) : Exception(message)
