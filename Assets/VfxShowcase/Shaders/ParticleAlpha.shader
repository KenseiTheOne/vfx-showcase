// Alpha-blended particle (smoke, dust): texture * vertex color * tint, soft-particle depth fade.
// _Emission adds a self-lit glow driven by vertex color, so smoke can start fire-lit and cool down.
Shader "VfxShowcase/ParticleAlpha"
{
    Properties
    {
        _MainTex ("Texture", 2D) = "white" {}
        _TintColor ("Tint", Color) = (1, 1, 1, 1)
        [HDR] _EmissionColor ("Emission (fire-lit)", Color) = (0, 0, 0, 0)
        _SoftFade ("Soft Fade Distance", Float) = 0.5
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "Queue" = "Transparent" "RenderPipeline" = "UniversalPipeline" "IgnoreProjector" = "True" "PreviewType" = "Plane" }
        Blend SrcAlpha OneMinusSrcAlpha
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

            CBUFFER_START(UnityPerMaterial)
                float4 _MainTex_ST;
                half4 _TintColor;
                half4 _EmissionColor;
                half _SoftFade;
            CBUFFER_END

            struct Attributes { float4 positionOS : POSITION; half4 color : COLOR; float2 uv : TEXCOORD0; };
            struct Varyings { float4 positionCS : SV_POSITION; half4 color : COLOR; float2 uv : TEXCOORD0; float4 screenPos : TEXCOORD1; };

            Varyings vert (Attributes v)
            {
                Varyings o;
                VertexPositionInputs p = GetVertexPositionInputs(v.positionOS.xyz);
                o.positionCS = p.positionCS;
                o.color = v.color;
                o.uv = TRANSFORM_TEX(v.uv, _MainTex);
                o.screenPos = ComputeScreenPos(p.positionCS);
                return o;
            }

            half4 frag (Varyings i) : SV_Target
            {
                half4 t = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv);
                float2 suv = i.screenPos.xy / i.screenPos.w;
                float sceneZ = LinearEyeDepth(SampleSceneDepth(suv), _ZBufferParams);
                half fade = saturate((sceneZ - i.screenPos.w) / max(_SoftFade, 1e-3));
                half3 rgb = t.rgb * i.color.rgb * _TintColor.rgb;
                // Fire-lit part: warm vertex colors (red >> blue) mean "still hot"; it fades as the
                // color-over-lifetime gradient cools to grey. Brightest where the puff is dense.
                half heat = saturate((i.color.r - i.color.b) * 2);
                rgb += _EmissionColor.rgb * heat * t.a * t.a;
                return half4(rgb, t.a * i.color.a * _TintColor.a * fade);
            }
            ENDHLSL
        }
    }
}
