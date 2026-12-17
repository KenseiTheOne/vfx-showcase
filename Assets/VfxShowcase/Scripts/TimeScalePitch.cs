using UnityEngine;

namespace VfxShowcase
{
    /// <summary>Pitches audio down in slow motion (0.25x time → about 0.55 pitch) for a cinematic feel.</summary>
    [RequireComponent(typeof(AudioSource))]
    public class TimeScalePitch : MonoBehaviour
    {
        public float slowPitch = 0.55f;
        AudioSource[] _sources;

        void Awake() => _sources = GetComponents<AudioSource>();

        void Update()
        {
            float p = Mathf.Lerp(slowPitch, 1f, Mathf.InverseLerp(0.25f, 1f, Time.timeScale));
            foreach (var s in _sources) s.pitch = p;
        }
    }
}
