using System;
using System.Collections;
using UnityEngine;

namespace VfxShowcase
{
    /// <summary>
    /// Fireball: grows in the caster's hand, then flies until a sphere cast hits something.
    /// "Body" systems vanish on impact; "trail" systems stop emitting and fade out on their own.
    /// </summary>
    public class Fireball : MonoBehaviour
    {
        public ParticleSystem[] body;
        public ParticleSystem[] trails;
        public ParticleSystem chargeSwirl;
        public Light pointLight;
        public float lightIntensity = 8f;
        public float radius = 0.15f;
        [Header("Audio")]
        public AudioSource oneShot;
        public AudioSource fireLoop;
        public AudioClip chargeClip;
        public AudioClip launchClip;
        public float loopVolume = 0.7f;

        public AnimationCurve chargeScale = AnimationCurve.EaseInOut(0, 0.2f, 1, 1);

        public void BeginCharge(Transform socket)
        {
            transform.SetParent(socket, false);
            transform.localPosition = Vector3.zero;
            SetCharge(0);
            if (chargeSwirl) chargeSwirl.Play();
            if (oneShot && chargeClip) AudioLog.PlayOneShot(oneShot, chargeClip, 0.8f);
            if (fireLoop) { fireLoop.volume = 0; AudioLog.Play(fireLoop); }
        }

        float _lightScale;
        float _seed;

        void Awake() => _seed = UnityEngine.Random.value * 100f;

        public void SetCharge(float t)
        {
            float s = chargeScale.Evaluate(Mathf.Clamp01(t));
            transform.localScale = Vector3.one * s;
            _lightScale = s;
            if (fireLoop) fireLoop.volume = loopVolume * Mathf.Clamp01(t) * 0.6f;
        }

        void Update()
        {
            if (!pointLight) return;
            float flicker = 1 + 0.25f * (Mathf.PerlinNoise(_seed, Time.time * 18f) * 2 - 1);
            pointLight.intensity = lightIntensity * _lightScale * flicker;
        }

        public void Launch(Vector3 dir, float speed, float maxDistance, Action<RaycastHit> onImpact)
        {
            transform.SetParent(null, true);
            transform.localScale = Vector3.one;
            transform.rotation = Quaternion.LookRotation(dir);
            if (chargeSwirl) chargeSwirl.Stop(true, ParticleSystemStopBehavior.StopEmitting);
            if (oneShot && launchClip) AudioLog.PlayOneShot(oneShot, launchClip, 1f);
            if (fireLoop) fireLoop.volume = loopVolume;
            StartCoroutine(Fly(dir, speed, maxDistance, onImpact));
        }

        IEnumerator Fly(Vector3 dir, float speed, float maxDistance, Action<RaycastHit> onImpact)
        {
            for (float travelled = 0; travelled < maxDistance;)
            {
                float step = speed * Time.deltaTime;
                if (Physics.SphereCast(transform.position, radius, dir, out var hit, step, ~0, QueryTriggerInteraction.Ignore))
                {
                    transform.position = hit.point;
                    Die();
                    onImpact?.Invoke(hit);
                    yield break;
                }
                transform.position += dir * step;
                travelled += step;
                yield return null;
            }
            Die();
        }

        void Die()
        {
            foreach (var p in body) if (p) p.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            foreach (var p in trails) if (p) p.Stop(true, ParticleSystemStopBehavior.StopEmitting);
            if (pointLight) pointLight.enabled = false;
            if (fireLoop) AudioLog.Stop(fireLoop);
            Destroy(gameObject, 3f);
        }
    }
}
