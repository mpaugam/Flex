# Moshi reflection (KotlinJsonAdapterFactory) reads the DTO classes and their constructors.
-keep class app.flex.mobile.data.api.** { *; }
-keepclassmembers class app.flex.mobile.data.api.** { <init>(...); <fields>; }
-keep class kotlin.Metadata { *; }

# Retrofit keeps generic signatures for its service interfaces.
-keepattributes Signature, InnerClasses, EnclosingMethod, RuntimeVisibleAnnotations, RuntimeVisibleParameterAnnotations
-keep,allowobfuscation,allowshrinking interface retrofit2.Call
-keep,allowobfuscation,allowshrinking class kotlin.coroutines.Continuation
