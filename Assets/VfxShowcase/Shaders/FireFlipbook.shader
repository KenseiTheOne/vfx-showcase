// Simulation-baked fire flipbook. Packed atlas: R = flame intensity (sqrt-encoded), G = lit smoke,
// A = coverage. Flame is colored per pixel through a blackbody ramp scaled by "heat" (Custom1.x),
// so a particle cools from white-yellow flame to dark smoke over its life. Frames are crossfaded
// with the particle system's AnimBlend stream. Premultiplied blending: flame glows, smoke occludes.
//
// Vertex streams (set by the builder): Position, Color, UV, UV2, AnimBlend, Custom1.x
//   → TEXCOORD0 = (uv0, uv1), TEXCOORD1 = (animBlend, heat)
Shader "VfxShowcase/FireFlipbook"
{
    Properties
    {
        _MainTex ("Packed Atlas (R fire, G smoke, A alpha)", 2D) = "black" {}
        _Ramp ("Blackbody Ramp", 2D) = "white" {}
        _FireIntensity ("Fire Intensity (HDR)", Float) = 6
        _FireGamma ("Fire Contrast", Float) = 1.3
        _SmokeColor ("Smoke Color", Color) = (0.32, 0.3, 0.29, 1)
        _SmokeFireLit ("Smoke Lit By Fire", Float) = 0.6
        _SmokeAmount ("Smoke Amount (0 = flame only)", Range(0, 1)) = 1
        _SoftFade ("Soft Fade Distance", Float) = 0.4
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "Queue" = "Transparent" "RenderPipeline" = "UniversalPipeline" "IgnoreProjector" = "True" "PreviewType" = "Plane" }
        Blend One OneMinusSrcAlpha
        ZWrite Off
        Cull Off

        Pass
        {
            Name "Unlit"
            Tags { "LightMode" = "UniversalForward" }

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"

            TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
            TEXTURE2D(_Ramp); SAMPLER(sampler_Ramp);

            CBUFFER_START(UnityPerMaterial)
                float4 _MainTex_ST;
                half _FireIntensity;
                half _FireGamma;
                half4 _SmokeColor;
                half _SmokeFireLit;
                half _SmokeAmount;
                half _SoftFade;
            CBUFFER_END

            struct Attributes
            {
                float4 positionOS : POSITION;
                half4 color : COLOR;
                float4 uvs : TEXCOORD0;   // xy = current frame, zw = next frame
                float2 blendHeat : TEXCOORD1; // x = AnimBlend, y = Custom1.x (heat)
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                half4 color : COLOR;
                float4 uvs : TEXCOORD0;
                float2 blendHeat : TEXCOORD1;
                float4 screenPos : TEXCOORD2;
            };

            Varyings vert (Attributes v)
            {
                Varyings o;
                VertexPositionInputs p = GetVertexPositionInputs(v.positionOS.xyz);
                o.positionCS = p.positionCS;
                o.color = v.color;
                o.uvs = v.uvs;
                o.blendHeat = v.blendHeat;
                o.screenPos = ComputeScreenPos(p.positionCS);
                return o;
            }

            half3 Blackbody(half t)
            {
                return SAMPLE_TEXTURE2D(_Ramp, sampler_Ramp, float2(saturate(t), 0.5)).rgb;
            }

            half4 frag (Varyings i) : SV_Target
            {
                half4 a = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uvs.xy);
                half4 b = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uvs.zw);
                half4 p = lerp(a, b, i.blendHeat.x);

                half heat = i.blendHeat.y;
                half fade = i.color.a;

                float2 suv = i.screenPos.xy / i.screenPos.w;
                float sceneZ = LinearEyeDepth(SampleSceneDepth(suv), _ZBufferParams);
                half soft = saturate((sceneZ - i.screenPos.w) / max(_SoftFade, 1e-3));

                // Flame: decode sqrt, apply heat, push contrast, color by temperature.
                half fire = saturate(pow(p.r * p.r * heat, _FireGamma));
                half3 flame = Blackbody(fire) * fire * _FireIntensity;

                // Smoke: baked lighting * tint, warmed from inside while the particle is still hot.
                half smokeA = p.a * fade * soft * _SmokeAmount;
                // Inner glow follows the baked shading (not flat coverage) and dies as the particle cools.
                half3 smoke = p.g * _SmokeColor.rgb * i.color.rgb;
                smoke += Blackbody(0.4) * _SmokeFireLit * smoothstep(0.55, 1.2, heat) * (0.2 + p.g);

                // Where flame burns, the volume is emissive and less occluding.
                half flameMask = saturate(fire * 2.5);
                half3 rgb = smoke * smokeA * (1 - flameMask) + flame * fade * soft;
                half alpha = smokeA * (1 - flameMask * 0.65);
                return half4(rgb, alpha);
            }
            ENDHLSL
        }
    }
}
