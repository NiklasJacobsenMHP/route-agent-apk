package com.routenavigator.aaos.data.polyline

import com.routenavigator.aaos.data.api.LatLng
import kotlin.math.pow

/**
 * Decoder for HERE Flexible Polyline format.
 *
 * Reference: https://github.com/heremaps/flexible-polyline
 *
 * The format encodes a sequence of lat/lng coordinate pairs as delta-encoded,
 * variable-length quantities using a custom base64-like alphabet. A header
 * byte encodes the coordinate precision and optional third dimension info.
 */
object FlexPolylineDecoder {

    // HERE Flexible Polyline decoding table (maps char code - 45 to value)
    private val DECODING_TABLE = intArrayOf(
        62, -1, -1, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, -1, -1, -1, -1, -1, -1, -1,
        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
        22, 23, 24, 25, -1, -1, -1, -1, 63, -1, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35,
        36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51
    )

    /**
     * Decode a HERE Flexible Polyline encoded string into a list of LatLng coordinates.
     *
     * @param encoded The encoded polyline string
     * @return List of decoded LatLng coordinates
     * @throws IllegalArgumentException if the encoded string is invalid
     */
    fun decode(encoded: String): List<LatLng> {
        if (encoded.isEmpty()) return emptyList()

        var index = 0

        // Decode header
        val (headerValue, newIndex) = decodeUnsignedValue(encoded, index)
        index = newIndex

        // Header contains: precision (4 bits), third dim type (3 bits), third dim precision (4 bits)
        val precision = headerValue and 0x0F
        val thirdDimType = (headerValue shr 4) and 0x07
        @Suppress("UNUSED_VARIABLE")
        val thirdDimPrecision = (headerValue shr 7) and 0x0F

        val multiplier = 10.0.pow(precision.toInt())
        val points = mutableListOf<LatLng>()
        var lat = 0L
        var lng = 0L

        // Decode delta-encoded coordinate pairs
        while (index < encoded.length) {
            val (latDelta, idx1) = decodeSignedValue(encoded, index)
            index = idx1
            val (lngDelta, idx2) = decodeSignedValue(encoded, index)
            index = idx2

            // Skip third dimension value if present
            if (thirdDimType != 0L) {
                val (_, idx3) = decodeSignedValue(encoded, index)
                index = idx3
            }

            lat += latDelta
            lng += lngDelta
            points.add(LatLng(lat / multiplier, lng / multiplier))
        }

        return points
    }

    /**
     * Decode a signed value using variable-length quantity encoding with ZigZag.
     */
    private fun decodeSignedValue(encoded: String, startIndex: Int): Pair<Long, Int> {
        val (unsignedValue, newIndex) = decodeUnsignedValue(encoded, startIndex)
        // ZigZag decode: restore sign
        val value = if (unsignedValue and 1L != 0L) {
            (unsignedValue shr 1).inv()
        } else {
            unsignedValue shr 1
        }
        return Pair(value, newIndex)
    }

    /**
     * Decode an unsigned variable-length quantity value.
     * Each character contributes 5 bits of data. The 6th bit (0x20) indicates continuation.
     */
    private fun decodeUnsignedValue(encoded: String, startIndex: Int): Pair<Long, Int> {
        var index = startIndex
        var result = 0L
        var shift = 0

        do {
            val charCode = encoded[index].code - 45
            require(charCode in DECODING_TABLE.indices) {
                "Invalid character '${encoded[index]}' at index $index"
            }
            val value = DECODING_TABLE[charCode]
            require(value != -1) {
                "Invalid character '${encoded[index]}' at index $index"
            }
            index++
            result = result or ((value.toLong() and 0x1F) shl shift)
            shift += 5
        } while (value and 0x20 != 0)

        return Pair(result, index)
    }
}
