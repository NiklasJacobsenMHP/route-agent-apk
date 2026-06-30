package com.routenavigator.aaos.di

import com.routenavigator.aaos.BuildConfig
import com.routenavigator.aaos.data.api.AgentApiService
import com.routenavigator.aaos.data.api.AgentApiServiceImpl
import com.routenavigator.aaos.data.location.LocationRepository
import com.routenavigator.aaos.data.location.LocationRepositoryImpl
import com.routenavigator.aaos.data.repository.PlaceRepository
import com.routenavigator.aaos.data.repository.PlaceRepositoryImpl
import com.routenavigator.aaos.data.repository.RouteRepository
import com.routenavigator.aaos.data.repository.RouteRepositoryImpl
import dagger.Binds
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit
import javax.inject.Named
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object AppModule {

    @Provides
    @Singleton
    fun provideOkHttpClient(): OkHttpClient {
        return OkHttpClient.Builder()
            .connectTimeout(30, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .build()
    }

    @Provides
    @Singleton
    fun provideJson(): Json {
        return Json {
            ignoreUnknownKeys = true
            isLenient = true
        }
    }

    @Provides
    @Singleton
    @Named("agentEndpoint")
    fun provideAgentEndpointUrl(): String {
        return BuildConfig.AGENT_ENDPOINT_URL
    }
}

@Module
@InstallIn(SingletonComponent::class)
abstract class BindingsModule {

    @Binds
    @Singleton
    abstract fun bindAgentApiService(impl: AgentApiServiceImpl): AgentApiService

    @Binds
    @Singleton
    abstract fun bindLocationRepository(impl: LocationRepositoryImpl): LocationRepository

    @Binds
    @Singleton
    abstract fun bindRouteRepository(impl: RouteRepositoryImpl): RouteRepository

    @Binds
    @Singleton
    abstract fun bindPlaceRepository(impl: PlaceRepositoryImpl): PlaceRepository
}
