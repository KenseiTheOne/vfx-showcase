using UnityEngine;

namespace VfxShowcase
{
    /// <summary>Trauma-based Perlin shake on the local transform; trauma decays over time.</summary>
    public class CameraShake : MonoBehaviour
    {
        public float maxOffset = 0.12f;
        public float maxAngle = 2.5f;
        public float frequency = 22f;
        public float decay = 1.6f;

        float _trauma;
        Vector3 _basePos;
        Quaternion _baseRot;

        void Awake()
        {
            _basePos = transform.localPosition;
            _baseRot = transform.localRotation;
        }

        public void AddTrauma(float amount) => _trauma = Mathf.Clamp01(_trauma + amount);

        void LateUpdate()
        {
            float s = _trauma * _trauma;
            float t = Time.time * frequency;
            transform.localPosition = _basePos + maxOffset * s * new Vector3(N(t, 1), N(t, 2), N(t, 3) * 0.5f);
            transform.localRotation = _baseRot * Quaternion.Euler(maxAngle * s * new Vector3(N(t, 4), N(t, 5), N(t, 6)));
            _trauma = Mathf.Max(0, _trauma - decay * Time.deltaTime);
        }

        // Sum of incommensurate sines rather than Mathf.PerlinNoise: sampling Perlin along its lattice gave a
        // one-frame camera jump at every integer t (visible as a flicker every ~11 frames in slow motion).
        static float N(float t, float seed) =>
            0.5f * Mathf.Sin(t * 1.00f + seed * 1.7f) + 0.3f * Mathf.Sin(t * 2.31f + seed * 4.1f) + 0.2f * Mathf.Sin(t * 3.73f + seed * 2.3f);
    }
}
