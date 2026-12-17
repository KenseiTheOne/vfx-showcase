using System.Collections;
using UnityEngine;

namespace VfxShowcase
{
    /// <summary>
    /// Impact explosion. Local +Z points along the surface normal. Plays every child particle system,
    /// drives the flash light and the heat-wave shells (sphere + wall ring + ground ring).
    /// </summary>
    public class Explosion : MonoBehaviour
    {
        public ParticleSystem[] systems;

        [Header("Light")]
        public Light flash;
        public float lightPeak = 60f;
        public float lightDuration = 0.9f;
        public AnimationCurve lightCurve = new(new Keyframe(0, 0), new Keyframe(0.04f, 1), new Keyframe(0.25f, 0.35f), new Keyframe(1, 0));

        [Header("Heat wave")]
        public Renderer shockSphere;
        public float sphereMaxScale = 9f;
        public float sphereDuration = 0.6f;
        public float sphereStrength = 0.12f;
        public Renderer wallRing;
        public float wallRingMaxScale = 7f;
        public Renderer groundRing;
        public float groundRingMaxScale = 16f;
        public float ringDuration = 0.85f;
        public float ringStrength = 0.07f;

        [Header("Audio")]
        public AudioSource audioSource;
        public AudioClip boom;
        public AudioClip debrisClip;
        public AudioClip embersClip;

        [Header("Ground")]
        public Transform groundDust;

        public float lifetime = 9f;

        static readonly int StrengthId = Shader.PropertyToID("_Strength");

        public void Play()
        {
            // Ground effects sit on the floor below the impact, laid flat (local XY plane → world XZ).
            var p = transform.position;
            var flat = Quaternion.Euler(90, 0, 0);
            if (groundRing) groundRing.transform.SetPositionAndRotation(new Vector3(p.x, 0.02f, p.z), flat);
            if (groundDust) groundDust.SetPositionAndRotation(new Vector3(p.x, 0.05f, p.z), flat);
            foreach (var s in systems) if (s) s.Play(false);
            if (audioSource) StartCoroutine(PlayAudio());
            StartCoroutine(Animate());
            Destroy(gameObject, lifetime);
        }

        IEnumerator Animate()
        {
            var block = new MaterialPropertyBlock();
            float end = Mathf.Max(lightDuration, sphereDuration, ringDuration);
            for (float t = 0; t <= end; t += Time.deltaTime)
            {
                if (flash)
                {
                    float k = Mathf.Clamp01(t / lightDuration);
                    flash.intensity = lightPeak * lightCurve.Evaluate(k) * (0.85f + 0.15f * Mathf.PerlinNoise(t * 30f, 0));
                }
                Shell(shockSphere, t / sphereDuration, sphereMaxScale, sphereStrength, block);
                Shell(wallRing, t / ringDuration, wallRingMaxScale, ringStrength, block);
                Shell(groundRing, t / ringDuration, groundRingMaxScale, ringStrength, block);
                yield return null;
            }
            if (flash) flash.enabled = false;
            foreach (var r in new[] { shockSphere, wallRing, groundRing }) if (r) r.enabled = false;
        }

        IEnumerator PlayAudio()
        {
            if (boom) AudioLog.PlayOneShot(audioSource, boom, 1f);
            yield return new WaitForSeconds(0.12f);
            if (debrisClip) AudioLog.PlayOneShot(audioSource, debrisClip, 0.8f);
            yield return new WaitForSeconds(0.25f);
            if (embersClip) AudioLog.PlayOneShot(audioSource, embersClip, 0.6f);
        }

        static void Shell(Renderer r, float k, float maxScale, float strength, MaterialPropertyBlock block)
        {
            if (!r) return;
            k = Mathf.Clamp01(k);
            float ease = 1 - (1 - k) * (1 - k) * (1 - k); // fast start, slow end
            r.transform.localScale = Vector3.one * Mathf.Lerp(0.2f, maxScale, ease);
            r.GetPropertyBlock(block);
            block.SetFloat(StrengthId, strength * (1 - k) * (1 - k));
            r.SetPropertyBlock(block);
            r.enabled = k < 1;
        }
    }
}
