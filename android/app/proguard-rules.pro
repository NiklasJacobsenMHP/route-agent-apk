# Add project specific ProGuard rules here.
# By default, the flags in this file are appended to flags specified
# in the SDK tools.

# Keep kotlinx-serialization classes
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt

-keepclassmembers class kotlinx.serialization.json.** {
    *** Companion;
}
-keepclasseswithmembers class kotlinx.serialization.json.** {
    kotlinx.serialization.KSerializer serializer(...);
}

-keep,includedescriptorclasses class com.routenavigator.aaos.**$$serializer { *; }
-keepclassmembers class com.routenavigator.aaos.** {
    *** Companion;
}
-keepclasseswithmembers class com.routenavigator.aaos.** {
    kotlinx.serialization.KSerializer serializer(...);
}
