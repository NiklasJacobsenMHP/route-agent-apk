package com.routenavigator.aaos.data.repository

import com.routenavigator.aaos.data.api.AgentApiService
import com.routenavigator.aaos.data.api.PlaceSuggestion
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Repository for place autocomplete (autosuggest) queries.
 *
 * Delegates to AgentApiService with location bias from the device GPS position.
 * Returns empty list on any failure — the UI treats this gracefully.
 */
interface PlaceRepository {
    suspend fun searchPlaces(query: String, locationBias: String?): List<PlaceSuggestion>
}

@Singleton
class PlaceRepositoryImpl @Inject constructor(
    private val apiService: AgentApiService
) : PlaceRepository {

    override suspend fun searchPlaces(query: String, locationBias: String?): List<PlaceSuggestion> {
        if (query.length < 2) return emptyList()

        return apiService.searchPlaces(
            query = query,
            at = locationBias,
            limit = 5
        ).getOrElse { emptyList() }
    }
}
