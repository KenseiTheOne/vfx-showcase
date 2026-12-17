using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace VfxShowcase
{
    /// <summary>
    /// Runs the demo loop: cast animation → fireball charges in the hand → flies to the wall →
    /// explosion, heat wave, wall breaks → pause → wall resets.
    /// Keys: Space cast, R reset wall, L toggle auto-loop, 1/2/3 time scale 1 / 0.5 / 0.2.
    /// </summary>
    public class ShowcaseDirector : MonoBehaviour
    {
        [Header("Actors")]
        public Animator caster;
        public Transform socket;
        public Transform aimTarget;
        public Fireball fireballPrefab;
        public Explosion explosionPrefab;

        [Header("Timing")]
        public float idleBeforeCast = 1.2f;
        [Range(0, 1)] public float chargeStartNormalized = 0.06f;
        [Range(0, 1)] public float releaseNormalized = 0.4f;
        public float fireballSpeed = 16f;
        public float pauseAfterImpact = 4.5f;
        public bool autoLoop = true;

        [Header("Wall")]
        public Transform wallRoot;
        public float blastRadius = 1.25f;
        public float looseRadius = 2.4f;
        public float blastImpulse = 13f;

        [Header("Camera")]
        public CameraShake cameraShake;
        public Volume impactVolume;
        public float impactVolumeDuration = 0.7f;

        public event System.Action Launched;
        public event System.Action Impacted;

        static readonly int CastHash = Animator.StringToHash("Cast");
        readonly List<(Rigidbody rb, Vector3 pos, Quaternion rot)> _bricks = new();
        bool _busy;
        float _baseFixedDelta;

        void Awake()
        {
            _baseFixedDelta = Time.fixedDeltaTime;
            if (wallRoot)
                foreach (var rb in wallRoot.GetComponentsInChildren<Rigidbody>())
                    _bricks.Add((rb, rb.transform.position, rb.transform.rotation));
            if (impactVolume) impactVolume.weight = 0;
        }

        void Start() => StartCoroutine(Loop());

        IEnumerator Loop()
        {
            while (true)
            {
                if (!autoLoop || _busy) { yield return null; continue; }
                yield return new WaitForSeconds(idleBeforeCast);
                if (!autoLoop || _busy) continue;
                yield return CastOnce();
                yield return new WaitForSeconds(pauseAfterImpact);
                ResetWall();
            }
        }

        void Update()
        {
#if ENABLE_INPUT_SYSTEM
            var kb = Keyboard.current;
            if (kb == null) return;
            if (kb.spaceKey.wasPressedThisFrame && !_busy) StartCoroutine(CastOnce());
            if (kb.rKey.wasPressedThisFrame) ResetWall();
            if (kb.lKey.wasPressedThisFrame) autoLoop = !autoLoop;
            if (kb.digit1Key.wasPressedThisFrame) SetTimeScale(1f);
            if (kb.digit2Key.wasPressedThisFrame) SetTimeScale(0.5f);
            if (kb.digit3Key.wasPressedThisFrame) SetTimeScale(0.2f);
#endif
        }

        void SetTimeScale(float s)
        {
            Time.timeScale = s;
            Time.fixedDeltaTime = _baseFixedDelta * s;
        }

        public IEnumerator CastOnce()
        {
            _busy = true;
            Fireball ball = null;
            if (caster)
            {
                caster.ResetTrigger(CastHash);
                caster.SetTrigger(CastHash);
                yield return WaitCastTime(chargeStartNormalized, 1.5f);
                ball = Instantiate(fireballPrefab);
                ball.BeginCharge(socket);
                float chargeFrom = CastTime();
                while (CastTime() < releaseNormalized && CastTime() >= 0)
                {
                    ball.SetCharge(Mathf.InverseLerp(chargeFrom, releaseNormalized, CastTime()));
                    yield return null;
                }
            }
            else
            {
                ball = Instantiate(fireballPrefab);
                ball.BeginCharge(socket);
                for (float t = 0; t < 0.6f; t += Time.deltaTime) { ball.SetCharge(t / 0.6f); yield return null; }
            }

            bool hit = false;
            ball.SetCharge(1);
            var dir = (aimTarget.position - socket.position).normalized;
            ball.Launch(dir, fireballSpeed, 40f, h => { hit = true; OnImpact(h); });
            Launched?.Invoke();
            while (!hit && ball) yield return null;
            _busy = false;
        }

        // Normalized time of the Cast state, or -1 while the animator is not in it.
        float CastTime()
        {
            var st = caster.GetCurrentAnimatorStateInfo(0);
            if (st.IsName("Cast")) return st.normalizedTime;
            var next = caster.GetNextAnimatorStateInfo(0);
            return next.IsName("Cast") ? next.normalizedTime : -1;
        }

        IEnumerator WaitCastTime(float normalized, float timeout)
        {
            for (float t = 0; t < timeout && CastTime() < normalized; t += Time.deltaTime)
                yield return null;
        }

        void OnImpact(RaycastHit h)
        {
            var fx = Instantiate(explosionPrefab, h.point, Quaternion.LookRotation(h.normal));
            fx.Play();
            BlastWall(h.point, h.normal);
            if (cameraShake) cameraShake.AddTrauma(0.75f);
            if (impactVolume) StartCoroutine(PulseVolume());
            Impacted?.Invoke();
        }

        void BlastWall(Vector3 point, Vector3 normal)
        {
            var center = point - normal * 0.25f;
            foreach (var (rb, _, _) in _bricks)
            {
                float d = Vector3.Distance(rb.position, point);
                if (d > looseRadius) continue;
                rb.isKinematic = false;
                rb.WakeUp();
                if (d <= blastRadius)
                {
                    rb.AddExplosionForce(blastImpulse, center, blastRadius * 2.2f, 0.35f, ForceMode.Impulse);
                    rb.AddTorque(Random.insideUnitSphere * blastImpulse * 0.15f, ForceMode.Impulse);
                }
            }
        }

        public void ResetWall()
        {
            foreach (var (rb, pos, rot) in _bricks)
            {
                if (!rb.isKinematic)
                {
                    rb.linearVelocity = Vector3.zero;
                    rb.angularVelocity = Vector3.zero;
                }
                rb.isKinematic = true;
                rb.transform.SetPositionAndRotation(pos, rot);
            }
            Physics.SyncTransforms();
        }

        IEnumerator PulseVolume()
        {
            for (float t = 0; t < impactVolumeDuration; t += Time.deltaTime)
            {
                float k = t / impactVolumeDuration;
                impactVolume.weight = Mathf.Clamp01(k < 0.08f ? k / 0.08f : 1 - (k - 0.08f) / 0.92f);
                yield return null;
            }
            impactVolume.weight = 0;
        }
    }
}
