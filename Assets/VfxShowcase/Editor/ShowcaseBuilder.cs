using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Object = UnityEngine.Object;

namespace VfxShowcase.EditorTools
{
    /// <summary>
    /// Builds the whole VFX showcase from code: textures, materials, URP settings, fireball and
    /// explosion prefabs, character import + animator, and the scene. Safe to re-run.
    /// </summary>
    public static class ShowcaseBuilder
    {
        const string Root = "Assets/VfxShowcase";
        const string CharacterFbx = Root + "/Character/Caster.fbx";
        const string ScenePath = Root + "/Scenes/VfxShowcase.unity";

        // Yaw applied to the imported character so it faces the wall (+Z). Tuned by looking at the scene.
        public static float CharacterYaw = 0f;
        const float WallZ = 7.5f;
        const float BrickDepth = 0.32f;

        [MenuItem("VfxShowcase/Build Everything")]
        public static string BuildAll()
        {
            TextureForge.GenerateAll();
            ConfigurePipeline();
            BuildMaterials();
            BuildFireballPrefab();
            BuildExplosionPrefab();
            bool hasCharacter = SetupCharacter();
            BuildScene();
            AssetDatabase.SaveAssets();
            return $"built (character: {(hasCharacter ? "Caster.fbx" : "placeholder")})";
        }

        [MenuItem("VfxShowcase/Rebuild Scene Only")]
        public static string RebuildScene()
        {
            BuildMaterials();
            BuildFireballPrefab();
            BuildExplosionPrefab();
            SetupCharacter();
            BuildScene();
            AssetDatabase.SaveAssets();
            return "scene rebuilt";
        }

        // ------------------------------------------------------------------ pipeline

        static void ConfigurePipeline()
        {
            for (int i = 0; i < QualitySettings.count; i++)
            {
                if (QualitySettings.GetRenderPipelineAssetAt(i) is not UniversalRenderPipelineAsset urp) continue;
                urp.supportsCameraOpaqueTexture = true;
                urp.supportsCameraDepthTexture = true;
                urp.supportsHDR = true;
                urp.msaaSampleCount = 4;
                var so = new SerializedObject(urp);
                // Full-resolution opaque copy: a downsampled one blurs the whole scene behind the heat wave.
                so.FindProperty("m_OpaqueDownsampling").intValue = 0;
                so.ApplyModifiedPropertiesWithoutUndo();
                EditorUtility.SetDirty(urp);
            }
        }

        // ------------------------------------------------------------------ materials

        static Material M(string name) => AssetDatabase.LoadAssetAtPath<Material>($"{Root}/Materials/{name}.mat");

        static Material Mat(string name, string shaderName, Action<Material> setup)
        {
            string path = $"{Root}/Materials/{name}.mat";
            var shader = Shader.Find(shaderName) ?? throw new Exception($"Shader not found: {shaderName}");
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (!m)
            {
                m = new Material(shader);
                AssetDatabase.CreateAsset(m, path);
            }
            else m.shader = shader;
            setup(m);
            EditorUtility.SetDirty(m);
            return m;
        }

        static void BuildMaterials()
        {
            const string lit = "Universal Render Pipeline/Lit";
            Mat("M_Floor", lit, m =>
            {
                m.SetTexture("_BaseMap", TextureForge.Load("T_Grid"));
                m.SetTextureScale("_BaseMap", new Vector2(8, 8)); // 40 m plane, 5 m per tile
                m.SetColor("_BaseColor", Color.white);
                m.SetFloat("_Smoothness", 0.55f);
                m.SetFloat("_Metallic", 0f);
            });
            var brickTints = new[] { new Color(0.56f, 0.36f, 0.27f), new Color(0.5f, 0.32f, 0.25f), new Color(0.62f, 0.42f, 0.32f), new Color(0.46f, 0.33f, 0.28f) };
            for (int i = 0; i < brickTints.Length; i++)
            {
                var tint = brickTints[i];
                Mat($"M_Brick_{i}", lit, m =>
                {
                    m.SetTexture("_BaseMap", TextureForge.Load("T_Brick"));
                    m.SetColor("_BaseColor", tint);
                    m.SetFloat("_Smoothness", 0.18f);
                });
            }
            Mat("M_Debris", lit, m => { m.SetColor("_BaseColor", new Color(0.32f, 0.22f, 0.17f)); m.SetFloat("_Smoothness", 0.1f); });

            const string add = "VfxShowcase/ParticleAdditive", alpha = "VfxShowcase/ParticleAlpha", heat = "VfxShowcase/HeatDistortion";
            Mat("M_Fire", add, m => { m.SetTexture("_MainTex", TextureForge.Load("T_Fire")); m.SetColor("_TintColor", Color.white); m.SetFloat("_Intensity", 3f); m.SetFloat("_SoftFade", 0.3f); });
            Mat("M_FireHot", add, m => { m.SetTexture("_MainTex", TextureForge.Load("T_Fire")); m.SetColor("_TintColor", Color.white); m.SetFloat("_Intensity", 5f); m.SetFloat("_SoftFade", 0.4f); });
            Mat("M_FireBurst", "VfxShowcase/FireFlipbook", m =>
            {
                m.SetTexture("_MainTex", TextureForge.Load("T_FireBurst_8x8"));
                m.SetTexture("_Ramp", TextureForge.Load("T_Blackbody"));
                m.SetFloat("_FireIntensity", 9f);
                m.SetColor("_SmokeColor", new Color(0.3f, 0.28f, 0.27f, 1f));
                m.SetFloat("_SoftFade", 0.6f);
            });
            Mat("M_FirePuff", "VfxShowcase/FireFlipbook", m =>
            {
                m.SetTexture("_MainTex", TextureForge.Load("T_FirePuff_8x8"));
                m.SetTexture("_Ramp", TextureForge.Load("T_Blackbody"));
                m.SetFloat("_FireIntensity", 6f);
                m.SetColor("_SmokeColor", new Color(0.3f, 0.28f, 0.27f, 1f));
                m.SetFloat("_SoftFade", 0.3f);
            });
            // The fireball in flight: same puff, flame only — smoke belongs to the explosion.
            Mat("M_FireTrail", "VfxShowcase/FireFlipbook", m =>
            {
                m.SetTexture("_MainTex", TextureForge.Load("T_FirePuff_8x8"));
                m.SetTexture("_Ramp", TextureForge.Load("T_Blackbody"));
                m.SetFloat("_FireIntensity", 6f);
                m.SetFloat("_SmokeAmount", 0f);
                m.SetFloat("_SoftFade", 0.3f);
            });
            Mat("M_Glow", add, m => { m.SetTexture("_MainTex", TextureForge.Load("T_Glow")); m.SetColor("_TintColor", Color.white); m.SetFloat("_Intensity", 2f); m.SetFloat("_SoftFade", 0.2f); });
            Mat("M_Flash", add, m => { m.SetTexture("_MainTex", TextureForge.Load("T_Glow")); m.SetColor("_TintColor", Color.white); m.SetFloat("_Intensity", 6f); m.SetFloat("_SoftFade", 0.5f); });
            Mat("M_Spark", add, m => { m.SetTexture("_MainTex", TextureForge.Load("T_Glow")); m.SetColor("_TintColor", Color.white); m.SetFloat("_Intensity", 8f); m.SetFloat("_SoftFade", 0.05f); });
            Mat("M_Smoke", alpha, m =>
            {
                m.SetTexture("_MainTex", TextureForge.Load("T_Smoke"));
                m.SetColor("_TintColor", new Color(0.85f, 0.85f, 0.88f, 1f));
                m.SetColor("_EmissionColor", new Color(4f, 1.4f, 0.35f, 0f));
                m.SetFloat("_SoftFade", 0.6f);
            });
            Mat("M_Dust", alpha, m =>
            {
                m.SetTexture("_MainTex", TextureForge.Load("T_Smoke"));
                m.SetColor("_TintColor", new Color(0.42f, 0.38f, 0.34f, 0.8f));
                m.SetColor("_EmissionColor", Color.clear);
                m.SetFloat("_SoftFade", 0.4f);
            });
            Mat("M_Heat", heat, m =>
            {
                m.SetTexture("_NoiseTex", TextureForge.Load("T_Noise"));
                m.SetTexture("_MaskTex", TextureForge.Load("T_SoftMask"));
                m.SetFloat("_Strength", 0.035f);
                m.SetFloat("_NoiseTiling", 1f);
                m.SetVector("_Scroll", new Vector4(0, -0.8f, 0, 0));
                m.SetFloat("_RimMode", 0);
                m.SetFloat("_Cull", (float)CullMode.Off);
            });
            // A gentler shimmer for the fireball in flight: without its smoke a full-strength trail reads as a
            // torn band along the horizon.
            Mat("M_HeatTrail", heat, m =>
            {
                m.SetTexture("_NoiseTex", TextureForge.Load("T_Noise"));
                m.SetTexture("_MaskTex", TextureForge.Load("T_SoftMask"));
                m.SetFloat("_Strength", 0.012f);
                m.SetFloat("_NoiseTiling", 1f);
                m.SetVector("_Scroll", new Vector4(0, -0.8f, 0, 0));
                m.SetFloat("_RimMode", 0);
                m.SetFloat("_Cull", (float)CullMode.Off);
            });
            Mat("M_HeatSphere", heat, m =>
            {
                m.SetTexture("_NoiseTex", TextureForge.Load("T_Noise"));
                m.SetTexture("_MaskTex", Texture2D.whiteTexture);
                m.SetFloat("_Strength", 0.12f);
                m.SetFloat("_NoiseTiling", 2f);
                m.SetVector("_Scroll", new Vector4(0.15f, 0.35f, 0, 0));
                m.SetFloat("_RimMode", 1);
                m.SetFloat("_RimPower", 2.5f);
                m.SetFloat("_Cull", (float)CullMode.Back);
            });
            Mat("M_HeatRing", heat, m =>
            {
                m.SetTexture("_NoiseTex", TextureForge.Load("T_Noise"));
                m.SetTexture("_MaskTex", TextureForge.Load("T_Ring"));
                m.SetFloat("_Strength", 0.07f);
                m.SetFloat("_NoiseTiling", 3f);
                m.SetVector("_Scroll", new Vector4(0.1f, 0.25f, 0, 0));
                m.SetFloat("_RimMode", 0);
                m.SetColor("_GlowColor", new Color(0.35f, 0.1f, 0.02f, 0));
                m.SetFloat("_Cull", (float)CullMode.Off);
            });
            AssetDatabase.SaveAssets();
        }

        // ------------------------------------------------------------------ particle helpers

        static ParticleSystem PS(Transform parent, string name, Material mat, Action<ParticleSystem> cfg)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.playOnAwake = false;
            main.loop = false;
            main.duration = 1f;
            main.scalingMode = ParticleSystemScalingMode.Hierarchy;
            main.startSpeed = 0;
            var em = ps.emission;
            em.rateOverTime = 0;
            var shape = ps.shape;
            shape.enabled = false;
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = mat;
            r.shadowCastingMode = ShadowCastingMode.Off;
            r.receiveShadows = false;
            r.maxParticleSize = 3f;
            cfg(ps);
            return ps;
        }

        static ParticleSystem.MinMaxCurve R(float a, float b) => new(a, b);

        static Gradient Grad(params (float t, Color c)[] keys)
        {
            var g = new Gradient();
            g.SetKeys(keys.Select(k => new GradientColorKey(k.c, k.t)).ToArray(),
                      keys.Select(k => new GradientAlphaKey(k.c.a, k.t)).ToArray());
            return g;
        }

        static AnimationCurve Curve(params (float t, float v)[] keys)
        {
            var c = new AnimationCurve(keys.Select(k => new Keyframe(k.t, k.v)).ToArray());
            for (int i = 0; i < c.length; i++) c.SmoothTangents(i, 0);
            return c;
        }

        static void Burst(ParticleSystem ps, int count, float time = 0)
        {
            var em = ps.emission;
            em.enabled = true;
            em.rateOverTime = 0;
            em.SetBursts(new[] { new ParticleSystem.Burst(time, (short)count) });
        }

        static void ColorLife(ParticleSystem ps, Gradient g) { var c = ps.colorOverLifetime; c.enabled = true; c.color = g; }
        static void SizeLife(ParticleSystem ps, AnimationCurve c) { var s = ps.sizeOverLifetime; s.enabled = true; s.size = new ParticleSystem.MinMaxCurve(1f, c); }
        static void Spin(ParticleSystem ps, float a, float b) { var r = ps.rotationOverLifetime; r.enabled = true; r.z = R(a, b); }
        static void Drag(ParticleSystem ps, float dampen) { var l = ps.limitVelocityOverLifetime; l.enabled = true; l.limit = 0.5f; l.dampen = dampen; }

        static void Shape(ParticleSystem ps, ParticleSystemShapeType type, float radius, float thickness = 1f)
        {
            var s = ps.shape;
            s.enabled = true;
            s.shapeType = type;
            s.radius = radius;
            s.radiusThickness = thickness;
        }

        static void Atlas(ParticleSystem ps)
        {
            var t = ps.textureSheetAnimation;
            t.enabled = true;
            t.mode = ParticleSystemAnimationMode.Grid;
            t.numTilesX = 2;
            t.numTilesY = 2;
            t.animation = ParticleSystemAnimationType.WholeSheet;
            t.frameOverTime = new ParticleSystem.MinMaxCurve(0f, 0.999f); // random constant tile per particle
        }

        static void Stretch(ParticleSystem ps, float velocityScale, float lengthScale = 1f)
        {
            var r = ps.GetComponent<ParticleSystemRenderer>();
            r.renderMode = ParticleSystemRenderMode.Stretch;
            r.velocityScale = velocityScale;
            r.lengthScale = lengthScale;
        }

        static void Collide(ParticleSystem ps, float bounce, float dampen, float lifetimeLoss)
        {
            var c = ps.collision;
            c.enabled = true;
            c.type = ParticleSystemCollisionType.World;
            c.mode = ParticleSystemCollisionMode.Collision3D;
            c.bounce = bounce;
            c.dampen = dampen;
            c.lifetimeLoss = lifetimeLoss;
            c.quality = ParticleSystemCollisionQuality.Medium;
            c.radiusScale = 0.5f;
        }

        static bool RealFire => M("M_FireBurst") && M("M_FireBurst").GetTexture("_MainTex");

        /// <summary>
        /// Switch a fire system to the simulation flipbook: 8x8 sheet played once over the lifetime,
        /// frame crossfade (AnimBlend) and a per-particle heat curve in Custom1.x.
        /// </summary>
        static void Flipbook(ParticleSystem ps, Material mat, AnimationCurve heat, float sizeMul, float lifeMul)
        {
            var r = ps.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = mat;
            r.SetActiveVertexStreams(new System.Collections.Generic.List<ParticleSystemVertexStream>
            {
                ParticleSystemVertexStream.Position, ParticleSystemVertexStream.Color,
                ParticleSystemVertexStream.UV, ParticleSystemVertexStream.UV2,
                ParticleSystemVertexStream.AnimBlend, ParticleSystemVertexStream.Custom1X,
            });
            var t = ps.textureSheetAnimation;
            t.enabled = true;
            t.mode = ParticleSystemAnimationMode.Grid;
            t.numTilesX = 8;
            t.numTilesY = 8;
            t.animation = ParticleSystemAnimationType.WholeSheet;
            t.frameOverTime = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.Linear(0, 0, 1, 1));
            t.cycleCount = 1;
            var cd = ps.customData;
            cd.enabled = true;
            cd.SetMode(ParticleSystemCustomData.Custom1, ParticleSystemCustomDataMode.Vector);
            cd.SetVectorComponentCount(ParticleSystemCustomData.Custom1, 1);
            cd.SetVector(ParticleSystemCustomData.Custom1, 0, new ParticleSystem.MinMaxCurve(1f, heat));
            // The flipbook carries its own color; vertex color only fades in/out.
            ColorLife(ps, Grad((0, A(Color.white, 0)), (0.06f, A(Color.white, 1)), (0.85f, A(Color.white, 1)), (1, A(Color.white, 0))));
            var m = ps.main;
            m.startColor = Color.white;
            m.startSizeMultiplier *= sizeMul;
            m.startLifetimeMultiplier *= lifeMul;
            r.maxParticleSize = 6f;
        }

        static void Fudge(ParticleSystem ps, float fudge) => ps.GetComponent<ParticleSystemRenderer>().sortingFudge = fudge;

        /// <summary>
        /// Pin a system's draw order. By default transparent systems are sorted by their bounds' distance, so a
        /// growing cloud's whole system jumps in front of / behind its neighbours; and the default in-system order
        /// (None) reshuffles cards whenever a particle dies. Both read as layers of smoke popping in and out.
        /// Order in layer wins over distance; an age sort keeps cards stable within the system.
        /// </summary>
        static void Layer(ParticleSystem ps, int order, ParticleSystemSortMode mode = ParticleSystemSortMode.OldestInFront)
        {
            var r = ps.GetComponent<ParticleSystemRenderer>();
            r.sortingOrder = order;
            r.sortMode = mode;
            r.sortingFudge = 0;
        }

        static readonly Color Hot = new(1f, 0.95f, 0.8f, 1f);
        static readonly Color Orange = new(1f, 0.55f, 0.12f, 1f);
        static readonly Color Ember = new(0.85f, 0.18f, 0.03f, 1f);

        static Color A(Color c, float a) { c.a = a; return c; }

        // ------------------------------------------------------------------ fireball

        static void BuildFireballPrefab()
        {
            var root = new GameObject("Fireball");
            var fb = root.AddComponent<Fireball>();

            var core = PS(root.transform, "Core", M("M_FireHot"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = true; m.maxParticles = 200;
                m.startLifetime = R(0.18f, 0.3f); m.startSpeed = R(0.1f, 0.5f); m.startSize = R(0.32f, 0.5f);
                m.startRotation = R(0, Mathf.PI * 2);
                ps.GetComponent<ParticleSystemRenderer>().sharedMaterial = M("M_FireHot");
                var e = ps.emission; e.rateOverTime = 90;
                Shape(ps, ParticleSystemShapeType.Sphere, 0.06f);
                ColorLife(ps, Grad((0, Hot), (0.35f, Orange), (1, A(Ember, 0))));
                SizeLife(ps, Curve((0, 0.6f), (0.4f, 1f), (1, 0.35f)));
                Spin(ps, -3, 3);
                Atlas(ps);
            });
            var hotCore = PS(root.transform, "HotCore", M("M_Glow"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = true;
                m.startLifetime = 0.1f; m.startSize = 0.42f; m.startColor = new Color(1f, 0.85f, 0.55f, 1f);
                var e = ps.emission; e.rateOverTime = 40;
            });
            var glow = PS(root.transform, "Glow", M("M_Glow"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = true;
                m.startLifetime = 0.12f; m.startSize = R(1.2f, 1.6f); m.startColor = new Color(1f, 0.42f, 0.08f, 0.45f);
                var e = ps.emission; e.rateOverTime = 30;
                Fudge(ps, 10);
            });
            var trail = PS(root.transform, "FireTrail", M("M_Fire"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = true; m.simulationSpace = ParticleSystemSimulationSpace.World;
                m.startLifetime = R(0.25f, 0.45f); m.startSpeed = R(0.2f, 0.8f); m.startSize = R(0.25f, 0.42f);
                m.startRotation = R(0, Mathf.PI * 2); m.maxParticles = 400;
                var e = ps.emission; e.rateOverDistance = 45;
                Shape(ps, ParticleSystemShapeType.Sphere, 0.08f);
                ColorLife(ps, Grad((0, Hot), (0.25f, Orange), (0.7f, A(Ember, 0.6f)), (1, A(Ember, 0))));
                SizeLife(ps, Curve((0, 1f), (1, 0.2f)));
                Spin(ps, -2, 2);
                Atlas(ps);
            });
            var smokeTrail = PS(root.transform, "SmokeTrail", M("M_Smoke"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = true; m.simulationSpace = ParticleSystemSimulationSpace.World;
                m.startLifetime = R(0.8f, 1.3f); m.startSpeed = R(0.05f, 0.3f); m.startSize = R(0.25f, 0.4f);
                m.startRotation = R(0, Mathf.PI * 2); m.gravityModifier = -0.04f;
                var e = ps.emission; e.rateOverDistance = 9;
                ColorLife(ps, Grad((0, new Color(1f, 0.6f, 0.35f, 0f)), (0.15f, new Color(0.8f, 0.5f, 0.35f, 0.45f)), (0.5f, new Color(0.45f, 0.45f, 0.46f, 0.3f)), (1, new Color(0.4f, 0.4f, 0.4f, 0f))));
                SizeLife(ps, Curve((0, 0.6f), (1, 1.8f)));
                Spin(ps, -0.6f, 0.6f);
                Atlas(ps);
                Fudge(ps, 40);
            });
            var sparks = PS(root.transform, "Sparks", M("M_Spark"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = true; m.simulationSpace = ParticleSystemSimulationSpace.World;
                m.startLifetime = R(0.2f, 0.45f); m.startSpeed = R(1f, 3.2f); m.startSize = R(0.025f, 0.05f);
                m.gravityModifier = 0.3f; m.startColor = new Color(1f, 0.85f, 0.5f, 1f);
                var e = ps.emission; e.rateOverTime = 45;
                Shape(ps, ParticleSystemShapeType.Sphere, 0.1f);
                ColorLife(ps, Grad((0, Hot), (0.5f, Orange), (1, A(Ember, 0))));
                Stretch(ps, 0.05f);
            });
            var heat = PS(root.transform, "HeatTrail", M("M_HeatTrail"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = true; m.simulationSpace = ParticleSystemSimulationSpace.World;
                m.startLifetime = R(0.25f, 0.4f); m.startSize = R(0.5f, 0.8f); m.startRotation = R(0, Mathf.PI * 2);
                var e = ps.emission; e.rateOverDistance = 12;
                ColorLife(ps, Grad((0, A(Color.white, 0)), (0.2f, A(Color.white, 1)), (1, A(Color.white, 0))));
                SizeLife(ps, Curve((0, 0.8f), (1, 1.7f)));
            });
            var swirl = PS(root.transform, "ChargeSwirl", M("M_Spark"), ps =>
            {
                var m = ps.main; m.loop = true; m.playOnAwake = false; m.scalingMode = ParticleSystemScalingMode.Local;
                m.startLifetime = R(0.25f, 0.35f); m.startSpeed = -1.6f; m.startSize = R(0.018f, 0.035f);
                var e = ps.emission; e.rateOverTime = 80;
                Shape(ps, ParticleSystemShapeType.Sphere, 0.45f, 0f);
                var v = ps.velocityOverLifetime; v.enabled = true; v.orbitalY = R(4f, 7f);
                ColorLife(ps, Grad((0, A(Orange, 0)), (0.3f, A(Orange, 1)), (1, A(Hot, 1))));
                Stretch(ps, 0.06f);
            });

            if (RealFire)
            {
                Flipbook(core, M("M_FireTrail"), Curve((0, 1.35f), (1, 0.85f)), 1.7f, 1.5f);
                Flipbook(trail, M("M_FireTrail"), Curve((0, 1.0f), (0.5f, 0.7f), (1, 0.3f)), 2.6f, 1.6f);
                var e = trail.emission; e.rateOverDistance = 34;
                var se = smokeTrail.emission; se.enabled = false;
                // The puff's first frames are a small round ball: start the trail where the flame is already torn.
                var ts = trail.textureSheetAnimation;
                ts.frameOverTime = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.Linear(0, 0.2f, 1, 1));
            }

            var lightGo = new GameObject("Light");
            lightGo.transform.SetParent(root.transform, false);
            var light = lightGo.AddComponent<Light>();
            light.type = LightType.Point;
            light.color = new Color(1f, 0.5f, 0.16f);
            light.range = 4.5f;
            light.intensity = 0;
            light.shadows = LightShadows.None;

            // Fixed draw order: smoke at the back, flame over it, additive glow on top.
            Layer(smokeTrail, 0);
            Layer(trail, 1, ParticleSystemSortMode.YoungestInFront);
            Layer(core, 2, ParticleSystemSortMode.YoungestInFront);
            foreach (var p in new[] { hotCore, glow, sparks, swirl }) Layer(p, 10, ParticleSystemSortMode.YoungestInFront);
            fb.body = new[] { core, hotCore, glow };
            fb.trails = new[] { trail, smokeTrail, sparks, heat };
            fb.chargeSwirl = swirl;
            fb.pointLight = light;
            fb.lightIntensity = 9f;

            fb.oneShot = Audio(root, 0.6f, 3f);
            fb.fireLoop = Audio(root, 0.8f, 3f);
            fb.fireLoop.clip = Clip("sfx_fire_loop");
            fb.fireLoop.loop = true;
            fb.fireLoop.dopplerLevel = 0.6f;
            fb.chargeClip = Clip("sfx_charge");
            fb.launchClip = Clip("sfx_launch");
            root.AddComponent<TimeScalePitch>();

            SavePrefab(root, $"{Root}/Prefabs/Fireball.prefab");
        }

        // ------------------------------------------------------------------ explosion

        static void BuildExplosionPrefab()
        {
            var root = new GameObject("Explosion");
            var ex = root.AddComponent<Explosion>();
            var t = root.transform;

            var flash = PS(t, "Flash", M("M_Flash"), ps =>
            {
                var m = ps.main; m.startLifetime = 0.16f; m.startSize = 5.5f; m.startColor = new Color(1f, 0.85f, 0.6f, 1f);
                Burst(ps, 1);
                ColorLife(ps, Grad((0, A(Color.white, 1)), (1, A(Orange, 0))));
                SizeLife(ps, Curve((0, 0.6f), (1, 1.2f)));
            });
            var fireballs = PS(t, "Fireballs", M("M_Fire"), ps =>
            {
                var m = ps.main; m.startLifetime = R(0.55f, 1.0f); m.startSpeed = R(2.5f, 6.5f); m.startSize = R(0.9f, 1.7f);
                m.startRotation = R(0, Mathf.PI * 2); m.gravityModifier = -0.15f;
                Burst(ps, 28);
                Shape(ps, ParticleSystemShapeType.Hemisphere, 0.25f);
                Drag(ps, 0.25f);
                ColorLife(ps, Grad((0, new Color(1f, 1f, 0.9f, 1f)), (0.15f, new Color(1f, 0.75f, 0.3f, 1f)), (0.45f, new Color(1f, 0.35f, 0.06f, 1f)), (0.75f, new Color(0.5f, 0.08f, 0.02f, 0.6f)), (1, new Color(0.2f, 0.03f, 0.01f, 0f))));
                SizeLife(ps, Curve((0, 0.5f), (0.35f, 1.15f), (1, 1.3f)));
                Spin(ps, -1.5f, 1.5f);
                Atlas(ps);
            });
            var licks = PS(t, "FireLicks", M("M_FireHot"), ps =>
            {
                var m = ps.main; m.startLifetime = R(0.3f, 0.5f); m.startSpeed = R(6f, 10f); m.startSize = R(0.35f, 0.6f);
                m.startRotation = R(0, Mathf.PI * 2);
                Burst(ps, 14, 0.02f);
                Shape(ps, ParticleSystemShapeType.Hemisphere, 0.1f);
                Drag(ps, 0.15f);
                ColorLife(ps, Grad((0, Hot), (0.4f, Orange), (1, A(Ember, 0))));
                SizeLife(ps, Curve((0, 1f), (1, 0.2f)));
                Atlas(ps);
            });
            var smoke = PS(t, "Smoke", M("M_Smoke"), ps =>
            {
                var m = ps.main; m.startDelay = 0.1f; m.startLifetime = R(2.5f, 4f); m.startSpeed = R(1f, 3f); m.startSize = R(1.6f, 3f);
                m.startRotation = R(0, Mathf.PI * 2); m.gravityModifier = -0.06f; m.duration = 5f;
                Burst(ps, 26);
                Shape(ps, ParticleSystemShapeType.Hemisphere, 0.5f);
                Drag(ps, 0.35f);
                var n = ps.noise; n.enabled = true; n.strength = 0.3f; n.frequency = 0.4f; n.scrollSpeed = 0.2f;
                ColorLife(ps, Grad((0, new Color(1f, 0.55f, 0.3f, 0f)), (0.08f, new Color(0.95f, 0.55f, 0.32f, 0.9f)), (0.3f, new Color(0.62f, 0.6f, 0.58f, 0.8f)), (0.7f, new Color(0.55f, 0.55f, 0.55f, 0.45f)), (1, new Color(0.5f, 0.5f, 0.5f, 0f))));
                SizeLife(ps, Curve((0, 0.6f), (0.3f, 1f), (1, 1.6f)));
                Spin(ps, -0.3f, 0.3f);
                Atlas(ps);
                Fudge(ps, 40);
            });
            var embers = PS(t, "Embers", M("M_Spark"), ps =>
            {
                var m = ps.main; m.startLifetime = R(0.6f, 1.6f); m.startSpeed = R(5f, 14f); m.startSize = R(0.025f, 0.06f);
                m.gravityModifier = 1f; m.maxParticles = 300; m.duration = 3f;
                Burst(ps, 90);
                Shape(ps, ParticleSystemShapeType.Hemisphere, 0.15f);
                Drag(ps, 0.08f);
                Collide(ps, 0.35f, 0.3f, 0.15f);
                ColorLife(ps, Grad((0, Hot), (0.3f, Orange), (0.8f, Ember), (1, A(Ember, 0))));
                Stretch(ps, 0.035f);
            });
            var debris = PS(t, "Debris", M("M_Debris"), ps =>
            {
                var m = ps.main; m.startLifetime = R(2f, 3f); m.startSpeed = R(3f, 8f); m.startSize = R(0.04f, 0.12f);
                m.startRotation3D = true;
                m.startRotationX = R(0, Mathf.PI * 2); m.startRotationY = R(0, Mathf.PI * 2); m.startRotationZ = R(0, Mathf.PI * 2);
                m.gravityModifier = 1f; m.duration = 3f;
                Burst(ps, 24);
                Shape(ps, ParticleSystemShapeType.Hemisphere, 0.25f);
                Collide(ps, 0.25f, 0.5f, 0f);
                var rot = ps.rotationOverLifetime; rot.enabled = true; rot.separateAxes = true;
                rot.x = R(-6, 6); rot.y = R(-6, 6); rot.z = R(-6, 6);
                var r = ps.GetComponent<ParticleSystemRenderer>();
                r.renderMode = ParticleSystemRenderMode.Mesh;
                r.mesh = Resources.GetBuiltinResource<Mesh>("Cube.fbx");
                r.shadowCastingMode = ShadowCastingMode.On;
                r.receiveShadows = true;
            });
            var fireLinger = PS(t, "LingeringFire", M("M_Fire"), ps =>
            {
                var m = ps.main; m.startDelay = 0.2f; m.duration = 1.6f; m.startLifetime = R(0.5f, 0.9f);
                m.startSpeed = R(0.3f, 0.8f); m.startSize = R(0.3f, 0.6f); m.startRotation = R(0, Mathf.PI * 2); m.gravityModifier = -0.35f;
                var e = ps.emission; e.rateOverTime = 20;
                Shape(ps, ParticleSystemShapeType.Hemisphere, 0.45f);
                ColorLife(ps, Grad((0, A(Hot, 0)), (0.15f, Orange), (0.7f, A(Ember, 0.7f)), (1, A(Ember, 0))));
                SizeLife(ps, Curve((0, 0.6f), (0.4f, 1f), (1, 0.3f)));
                Atlas(ps);
            });
            var haze = PS(t, "HeatHaze", M("M_Heat"), ps =>
            {
                var m = ps.main; m.startDelay = 0.1f; m.duration = 2.6f; m.startLifetime = R(1.2f, 1.8f);
                m.startSpeed = R(0.2f, 0.5f); m.startSize = R(0.9f, 1.8f); m.startRotation = R(0, Mathf.PI * 2);
                m.gravityModifier = -0.4f; m.simulationSpace = ParticleSystemSimulationSpace.World;
                var e = ps.emission; e.rateOverTime = 14;
                Shape(ps, ParticleSystemShapeType.Hemisphere, 0.5f);
                ColorLife(ps, Grad((0, A(Color.white, 0)), (0.2f, A(Color.white, 1)), (0.7f, A(Color.white, 0.8f)), (1, A(Color.white, 0))));
                SizeLife(ps, Curve((0, 0.7f), (1, 1.5f)));
            });

            if (RealFire)
            {
                Flipbook(fireballs, M("M_FireBurst"), Curve((0, 2.1f), (0.3f, 1.65f), (0.55f, 0.95f), (1, 0.3f)), 3.0f, 2.3f);
                Burst(fireballs, 7);
                var fm = fireballs.main; fm.startSpeed = R(0.6f, 1.8f); fm.gravityModifier = -0.05f;
                Spin(fireballs, -0.25f, 0.25f);
                Flipbook(licks, M("M_FirePuff"), Curve((0, 1.9f), (0.5f, 1.4f), (1, 0.6f)), 2.2f, 1.6f);
                Burst(licks, 16, 0.02f);
                Flipbook(fireLinger, M("M_FirePuff"), Curve((0, 1.1f), (1, 0.5f)), 1.8f, 1.3f);
                // The flipbooks carry their own fire-lit smoke: the old cards become a dark, barely warm backing
                // instead of a flat orange glow on top of the simulation.
                Burst(smoke, 10);
                ColorLife(smoke, Grad((0, new Color(0.5f, 0.42f, 0.36f, 0f)), (0.15f, new Color(0.42f, 0.4f, 0.39f, 0.55f)), (0.6f, new Color(0.36f, 0.36f, 0.36f, 0.35f)), (1, new Color(0.32f, 0.32f, 0.32f, 0f))));
                var sm = smoke.main; sm.startDelay = 0.35f;
            }

            var dustGo = new GameObject("GroundDust");
            dustGo.transform.SetParent(t, false);
            var dust = PS(dustGo.transform, "Dust", M("M_Dust"), ps =>
            {
                var m = ps.main; m.startDelay = 0.05f; m.startLifetime = R(1.2f, 2f); m.startSpeed = R(3f, 5f);
                m.startSize = R(0.8f, 1.4f); m.startRotation = R(0, Mathf.PI * 2); m.duration = 2f;
                Burst(ps, 30);
                Shape(ps, ParticleSystemShapeType.Circle, 0.3f);
                Drag(ps, 0.3f);
                ColorLife(ps, Grad((0, new Color(0.5f, 0.45f, 0.4f, 0f)), (0.2f, new Color(0.45f, 0.4f, 0.36f, 0.5f)), (1, new Color(0.4f, 0.37f, 0.34f, 0f))));
                SizeLife(ps, Curve((0, 0.5f), (1, 1.6f)));
                Atlas(ps);
            });

            ex.shockSphere = Shell(t, "ShockSphere", PrimitiveType.Sphere, M("M_HeatSphere"), Vector3.zero);
            ex.wallRing = Shell(t, "WallRing", PrimitiveType.Quad, M("M_HeatRing"), new Vector3(0, 0, 0.05f));
            ex.groundRing = Shell(t, "GroundRing", PrimitiveType.Quad, M("M_HeatRing"), Vector3.zero);
            ex.groundDust = dustGo.transform;

            var lightGo = new GameObject("FlashLight");
            lightGo.transform.SetParent(t, false);
            lightGo.transform.localPosition = new Vector3(0, 0, 0.7f);
            var light = lightGo.AddComponent<Light>();
            light.type = LightType.Point;
            light.color = new Color(1f, 0.55f, 0.2f);
            light.range = 11f;
            light.intensity = 0;
            light.shadows = LightShadows.Soft;
            ex.flash = light;

            Layer(smoke, 0);
            Layer(dust, 1);
            Layer(fireballs, 2, ParticleSystemSortMode.YoungestInFront);
            Layer(licks, 3, ParticleSystemSortMode.YoungestInFront);
            Layer(fireLinger, 4, ParticleSystemSortMode.YoungestInFront);
            Layer(flash, 10, ParticleSystemSortMode.YoungestInFront);
            Layer(embers, 10, ParticleSystemSortMode.YoungestInFront);
            ex.systems = new[] { flash, fireballs, licks, smoke, embers, debris, fireLinger, haze, dust };
            ex.audioSource = Audio(root, 0.4f, 6f);
            ex.audioSource.priority = 0;
            ex.boom = Clip("sfx_explosion");
            ex.debrisClip = Clip("sfx_debris");
            ex.embersClip = Clip("sfx_embers");
            root.AddComponent<TimeScalePitch>();
            SavePrefab(root, $"{Root}/Prefabs/Explosion.prefab");
        }

        static AudioClip Clip(string name) => AssetDatabase.LoadAssetAtPath<AudioClip>($"{Root}/Audio/{name}.wav");

        static AudioSource Audio(GameObject go, float spatial, float minDistance)
        {
            var a = go.AddComponent<AudioSource>();
            a.playOnAwake = false;
            a.spatialBlend = spatial;
            a.rolloffMode = AudioRolloffMode.Linear;
            a.minDistance = minDistance;
            a.maxDistance = 40f;
            return a;
        }

        static Renderer Shell(Transform parent, string name, PrimitiveType type, Material mat, Vector3 localPos)
        {
            var go = GameObject.CreatePrimitive(type);
            go.name = name;
            Object.DestroyImmediate(go.GetComponent<Collider>());
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localScale = Vector3.one * 0.2f;
            var r = go.GetComponent<Renderer>();
            r.sharedMaterial = mat;
            r.shadowCastingMode = ShadowCastingMode.Off;
            r.receiveShadows = false;
            r.enabled = false;
            return r;
        }

        static void SavePrefab(GameObject root, string path)
        {
            PrefabUtility.SaveAsPrefabAsset(root, path);
            Object.DestroyImmediate(root);
        }

        // ------------------------------------------------------------------ character

        static bool SetupCharacter()
        {
            if (AssetImporter.GetAtPath(CharacterFbx) is not ModelImporter mi) return false;
            mi.animationType = ModelImporterAnimationType.Generic;
            mi.importAnimation = true;
            mi.optimizeGameObjects = false;
            var clips = mi.defaultClipAnimations;
            foreach (var c in clips)
            {
                string n = c.name.ToLowerInvariant();
                if (n.Contains("idle")) { c.name = "Idle"; c.loopTime = true; }
                else if (n.Contains("cast")) { c.name = "Cast"; c.loopTime = false; }
            }
            mi.clipAnimations = clips;
            mi.SaveAndReimport();

            var all = AssetDatabase.LoadAllAssetsAtPath(CharacterFbx).OfType<AnimationClip>().Where(c => !c.name.StartsWith("__preview__")).ToArray();
            var idle = all.FirstOrDefault(c => c.name == "Idle");
            var cast = all.FirstOrDefault(c => c.name == "Cast");

            string ctrlPath = Root + "/Character/Caster.controller";
            AssetDatabase.DeleteAsset(ctrlPath);
            var ctrl = AnimatorController.CreateAnimatorControllerAtPath(ctrlPath);
            ctrl.AddParameter("Cast", AnimatorControllerParameterType.Trigger);
            var sm = ctrl.layers[0].stateMachine;
            var sIdle = sm.AddState("Idle");
            sIdle.motion = idle;
            var sCast = sm.AddState("Cast");
            sCast.motion = cast;
            sm.defaultState = sIdle;
            var go = sIdle.AddTransition(sCast);
            go.AddCondition(AnimatorConditionMode.If, 0, "Cast");
            go.hasExitTime = false;
            go.duration = 0.08f;
            var back = sCast.AddTransition(sIdle);
            back.hasExitTime = true;
            back.exitTime = 0.94f;
            back.duration = 0.15f;
            return true;
        }

        // ------------------------------------------------------------------ scene

        static void BuildScene()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var bg = new Color(0.018f, 0.02f, 0.028f);

            RenderSettings.skybox = null;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.17f, 0.18f, 0.23f);
            RenderSettings.ambientEquatorColor = new Color(0.1f, 0.1f, 0.11f);
            RenderSettings.ambientGroundColor = new Color(0.02f, 0.02f, 0.02f);
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogDensity = 0.022f;
            RenderSettings.fogColor = bg;

            // Lights: cool dim key + cool rim so the fire is the warm hero light.
            var key = new GameObject("KeyLight").AddComponent<Light>();
            key.type = LightType.Directional;
            key.transform.rotation = Quaternion.Euler(38, -35, 0);
            key.intensity = 1.1f;
            key.color = new Color(0.7f, 0.78f, 1f);
            key.shadows = LightShadows.Soft;
            key.shadowStrength = 0.8f;

            var rim = new GameObject("RimLight").AddComponent<Light>();
            rim.type = LightType.Spot;
            rim.transform.position = new Vector3(-2.5f, 3.4f, -2.5f);
            rim.transform.LookAt(new Vector3(0, 1.2f, 0));
            rim.range = 10f;
            rim.spotAngle = 45f;
            rim.intensity = 25f;
            rim.color = new Color(0.55f, 0.7f, 1f);

            // Soft warm fill on the caster from the camera side, so the hero reads against the dark.
            var fill = new GameObject("CasterFill").AddComponent<Light>();
            fill.type = LightType.Point;
            fill.transform.position = new Vector3(2.4f, 2.3f, 1.2f);
            fill.range = 6f;
            fill.intensity = 4f;
            fill.color = new Color(1f, 0.9f, 0.8f);

            // Showcase floor.
            var floor = GameObject.CreatePrimitive(PrimitiveType.Plane);
            floor.name = "ShowcaseFloor";
            floor.transform.localScale = new Vector3(4, 1, 4);
            floor.transform.position = new Vector3(0, 0, 4);
            floor.GetComponent<Renderer>().sharedMaterial = M("M_Floor");

            var wall = BuildWall();

            // Character (or a placeholder until the FBX exists).
            Transform socket;
            Animator animator = null;
            var model = AssetDatabase.LoadAssetAtPath<GameObject>(CharacterFbx);
            GameObject character;
            if (model)
            {
                character = (GameObject)PrefabUtility.InstantiatePrefab(model);
                character.name = "Caster";
                character.transform.SetPositionAndRotation(Vector3.zero, Quaternion.Euler(0, CharacterYaw, 0));
                // GetComponent returns a fake-null in the editor, so no "??" here.
                animator = character.GetComponent<Animator>();
                if (!animator) animator = character.AddComponent<Animator>();
                animator.runtimeAnimatorController = AssetDatabase.LoadAssetAtPath<RuntimeAnimatorController>(Root + "/Character/Caster.controller");
                animator.applyRootMotion = false;
                animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
                socket = FindDeep(character.transform, "FireballSocket") ?? FindDeep(character.transform, "RightHand");
                foreach (var smr in character.GetComponentsInChildren<SkinnedMeshRenderer>()) smr.updateWhenOffscreen = true;
            }
            else
            {
                character = GameObject.CreatePrimitive(PrimitiveType.Capsule);
                character.name = "CasterPlaceholder";
                character.transform.position = new Vector3(0, 0.925f, 0);
                character.transform.localScale = new Vector3(0.6f, 0.925f, 0.6f);
                Object.DestroyImmediate(character.GetComponent<Collider>());
                socket = null;
            }
            if (!socket)
            {
                socket = new GameObject("FireballSocket").transform;
                socket.position = new Vector3(0.3f, 1.4f, 0.45f);
            }

            var aim = new GameObject("AimTarget").transform;
            aim.position = new Vector3(0, 1.35f, WallZ - BrickDepth * 0.5f);

            // Camera rig: drift on the rig, shake on the camera.
            var pivot = new GameObject("CameraPivot").transform;
            pivot.position = new Vector3(0.2f, 1.2f, 3.3f);
            var rig = new GameObject("CameraRig").transform;
            rig.position = new Vector3(6.4f, 1.75f, -2.6f);
            rig.LookAt(pivot);
            rig.gameObject.AddComponent<CameraDrift>().lookAt = pivot;
            var camGo = new GameObject("Main Camera") { tag = "MainCamera" };
            camGo.transform.SetParent(rig, false);
            var cam = camGo.AddComponent<Camera>();
            cam.fieldOfView = 40f;
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = bg;
            cam.nearClipPlane = 0.1f;
            cam.farClipPlane = 200f;
            cam.allowHDR = true;
            var camData = cam.GetUniversalAdditionalCameraData();
            camData.renderPostProcessing = true;
            camData.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing;
            camData.antialiasingQuality = AntialiasingQuality.High;
            camGo.AddComponent<AudioListener>();
            var shake = camGo.AddComponent<CameraShake>();

            // Post-processing.
            var post = new GameObject("PostFX").AddComponent<Volume>();
            post.isGlobal = true;
            post.sharedProfile = ShowcaseProfile();
            var impact = new GameObject("ImpactFX").AddComponent<Volume>();
            impact.isGlobal = true;
            impact.priority = 1;
            impact.weight = 0;
            impact.sharedProfile = ImpactProfile();

            var director = new GameObject("ShowcaseDirector").AddComponent<ShowcaseDirector>();
            director.caster = animator;
            director.socket = socket;
            director.aimTarget = aim;
            director.fireballPrefab = AssetDatabase.LoadAssetAtPath<Fireball>(Root + "/Prefabs/Fireball.prefab");
            director.explosionPrefab = AssetDatabase.LoadAssetAtPath<Explosion>(Root + "/Prefabs/Explosion.prefab");
            director.wallRoot = wall;
            director.cameraShake = shake;
            director.impactVolume = impact;

            var take = director.gameObject.AddComponent<RecordingSequence>();
            take.director = director;
            take.cameraRig = rig.GetComponent<CameraDrift>();
            take.enabled = false; // switched on by VfxShowcase/Record Video

            EditorSceneManager.SaveScene(EditorSceneManager.GetActiveScene(), ScenePath);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
        }

        static Transform BuildWall()
        {
            var wall = new GameObject("BrickWall").transform;
            var size = new Vector3(0.5f, 0.25f, BrickDepth);
            const float gap = 0.012f;
            const int rows = 11, cols = 14;
            var mats = Enumerable.Range(0, 4).Select(i => M($"M_Brick_{i}")).ToArray();
            var rng = new System.Random(5);
            for (int r = 0; r < rows; r++)
            {
                bool offset = r % 2 == 1;
                int count = offset ? cols - 1 : cols;
                float y = size.y * 0.5f + r * (size.y + gap);
                for (int c = 0; c < count; c++)
                {
                    float x = -cols * (size.x + gap) * 0.5f + (size.x + gap) * (c + 0.5f) + (offset ? (size.x + gap) * 0.5f : 0);
                    var b = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    b.name = $"Brick_{r}_{c}";
                    b.transform.SetParent(wall, false);
                    b.transform.position = new Vector3(x, y, WallZ);
                    b.transform.localScale = size;
                    b.GetComponent<Renderer>().sharedMaterial = mats[rng.Next(mats.Length)];
                    var rb = b.AddComponent<Rigidbody>();
                    rb.mass = 2f;
                    rb.isKinematic = true;
                    rb.interpolation = RigidbodyInterpolation.Interpolate;
                }
            }
            return wall;
        }

        static Transform FindDeep(Transform t, string name)
        {
            if (t.name == name) return t;
            foreach (Transform c in t)
            {
                var f = FindDeep(c, name);
                if (f) return f;
            }
            return null;
        }

        // ------------------------------------------------------------------ volume profiles

        static VolumeProfile Profile(string name)
        {
            string path = $"{Root}/Settings/{name}.asset";
            AssetDatabase.DeleteAsset(path);
            var p = ScriptableObject.CreateInstance<VolumeProfile>();
            AssetDatabase.CreateAsset(p, path);
            return p;
        }

        static T Add<T>(VolumeProfile p) where T : VolumeComponent
        {
            var c = p.Add<T>(false);
            c.name = typeof(T).Name;
            AssetDatabase.AddObjectToAsset(c, p);
            return c;
        }

        static VolumeProfile ShowcaseProfile()
        {
            var p = Profile("VP_Showcase");
            var bloom = Add<Bloom>(p);
            bloom.threshold.Override(1.0f);
            bloom.intensity.Override(1.1f);
            bloom.scatter.Override(0.72f);
            bloom.highQualityFiltering.Override(true);
            Add<Tonemapping>(p).mode.Override(TonemappingMode.ACES);
            var color = Add<ColorAdjustments>(p);
            color.postExposure.Override(0.2f);
            color.contrast.Override(12f);
            color.saturation.Override(5f);
            var vig = Add<Vignette>(p);
            vig.intensity.Override(0.32f);
            vig.smoothness.Override(0.45f);
            AssetDatabase.SaveAssets();
            return p;
        }

        static VolumeProfile ImpactProfile()
        {
            var p = Profile("VP_Impact");
            Add<ChromaticAberration>(p).intensity.Override(0.65f);
            var lens = Add<LensDistortion>(p);
            lens.intensity.Override(-0.18f);
            Add<ColorAdjustments>(p).postExposure.Override(0.6f);
            AssetDatabase.SaveAssets();
            return p;
        }
    }
}
