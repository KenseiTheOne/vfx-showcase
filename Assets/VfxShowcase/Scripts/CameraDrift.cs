using UnityEngine;

namespace VfxShowcase
{
    /// <summary>
    /// Slow cinematic sway of the camera rig around its start pose (+ an animatable offset),
    /// always looking at a pivot. Uses scaled time so recordings with a fixed frame rate stay smooth.
    /// </summary>
    public class CameraDrift : MonoBehaviour
    {
        public Transform lookAt;
        public Vector3 amplitude = new(0.35f, 0.12f, 0.25f);
        public float period = 14f;
        public Vector3 offset;
        Vector3 _start;

        void Awake() => _start = transform.position;

        void LateUpdate()
        {
            float t = Time.time * Mathf.PI * 2 / period;
            transform.position = _start + offset + Vector3.Scale(amplitude, new Vector3(Mathf.Sin(t), Mathf.Sin(t * 0.7f), Mathf.Cos(t * 0.5f)));
            if (lookAt) transform.rotation = Quaternion.LookRotation(lookAt.position - transform.position);
        }
    }
}
