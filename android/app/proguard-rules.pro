# Keep serialized DTO field names (we do not obfuscate, but be explicit).
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.**
-keepclassmembers class net.hydra.assistant.data.** {
    *** Companion;
}
-keepclasseswithmembers class net.hydra.assistant.data.** {
    kotlinx.serialization.KSerializer serializer(...);
}
