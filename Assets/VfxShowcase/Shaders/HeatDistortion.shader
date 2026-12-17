// Screen-space heat distortion: offsets the camera opaque texture by scrolling noise.
// Mask = _MaskTex * vertex alpha (particles, rings) and, in rim mode, a fresnel shell (shockwave sphere).
// Drawn just before regular transparents so fire and smoke stay on top of the distorted scene.
Shader "VfxShowcase/HeatDistortion"
{
    Properties
    {
        _NoiseTex ("Noise (RG = offset)", 2D) = "gray" {}
        _MaskTex ("Mask (R)", 2D) = "white" {}
        _Strength ("Strength", Range(0, 0.3)) = 0.03
        _NoiseTiling ("Noise Tiling", Float) = 1
        _Scroll ("Scroll (XY)", Vector) = (0, 0.6, 0, 0)
        [Toggle] _RimMode ("Rim Mode (sphere shell)", Float) = 0
        _RimPower ("Rim Power", Float) = 3
        [HDR] _GlowColor ("Heat Glow", Color) = (0, 0, 0, 0)
        [Enum(UnityEngine.Rendering.CullMode)] _Cull ("Cull", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "Queue" = "Transparent-10" "RenderPipeline" = "UniversalPipeline" "IgnoreProjector" = "True" "PreviewType" = "Plane" }
        Blend SrcAlpha OneMinusSrcAlpha
        ZWrite Off
        Cull [_Cull]

        Pass
        {
            Name "Distort"
            Tags { "LightMode" = "UniversalForward" }

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareOpaqueTexture.hlsl"

            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);
            TEXTURE2D(_MaskTex); SAMPLER(sampler_MaskTex);

            CBUFFER_START(UnityPerMaterial)
                float4 _NoiseTex_ST;
                float4 _MaskTex_ST;
                half _Strength;
                half _NoiseTiling;
                float4 _Scroll;
                half _RimMode;
                half _RimPower;
                half4 _GlowColor;
            CBUFFER_END

            struct Attributes { float4 positionOS : POSITION; float3 normalOS : NORMAL; half4 color : COLOR; float2 uv : TEXCOORD0; };
            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                half4 color : COLOR;
                float2 uv : TEXCOORD0;
                float4 screenPos : TEXCOORD1;
                float3 normalWS : TEXCOORD2;
                float3 positionWS : TEXCOORD3;
            };

            Varyings vert (Attributes v)
            {
                Varyings o;
                VertexPositionInputs p = GetVertexPositionInputs(v.positionOS.xyz);
                o.positionCS = p.positionCS;
                o.positionWS = p.positionWS;
                o.normalWS = TransformObjectToWorldNormal(v.normalOS);
                o.color = v.color;
                o.uv = v.uv;
                o.screenPos = ComputeScreenPos(p.positionCS);
                return o;
            }

            half4 frag (Varyings i) : SV_Target
            {
                half mask = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, i.uv).r * i.color.a;

                float3 n = normalize(i.normalWS);
                float3 viewDir = GetWorldSpaceNormalizeViewDir(i.positionWS);
                half ndv = saturate(abs(dot(n, viewDir)));
                // Shell: strongest just inside the silhouette, fading at the very edge.
                half rim = pow(1 - ndv, _RimPower) * smoothstep(0.0, 0.2, ndv) * 4;
                mask *= lerp(1, rim, _RimMode);

                float2 nuv = i.uv * _NoiseTiling + _Time.y * _Scroll.xy;
                float2 offset = (SAMPLE_TEXTURE2D(_NoiseTex, sampler_NoiseTex, nuv).rg * 2 - 1) * _Strength * mask;
                // Lens push along the view-space normal makes the sphere read as a refracting shell.
                float3 nVS = mul((float3x3)UNITY_MATRIX_V, n);
                offset += nVS.xy * _Strength * mask * 0.5 * _RimMode;

                float2 suv = i.screenPos.xy / i.screenPos.w;
                half3 col = SampleSceneColor(suv + offset) + _GlowColor.rgb * mask;
                return half4(col, saturate(mask * 6));
            }
            ENDHLSL
        }
    }
}
