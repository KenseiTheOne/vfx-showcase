using System.Collections;
using UnityEngine;

namespace VfxShowcase
{
    /// <summary>
    /// Scripted take for the showcase video: one cast at full speed, wall reset, then a slow-motion
    /// replay with a camera push-in from release to aftermath. Enabled by the editor recorder.
    /// </summary>
    public class RecordingSequence : MonoBehaviour
    {
        public static bool Finished { get; private set; }

        public ShowcaseDirector director;
        public CameraDrift cameraRig;
        public float slowScale = 0.25f;
        public Vector3 pushIn = new(-1.6f, -0.15f, 1.9f);

        bool _launched, _impacted;
        float _baseFixedDelta;

        // Setup lives in Start, not Awake: Awake runs even on a disabled component,
        // and this take must only take over the director when the recorder enabled it.
        IEnumerator Start()
        {
            Finished = false;
            _baseFixedDelta = Time.fixedDeltaTime;
            director.autoLoop = false;
            director.Launched += () => _launched = true;
            director.Impacted += () => _impacted = true;

            yield return new WaitForSeconds(1.0f);

            // Take 1: real time.
            yield return director.CastOnce();
            yield return new WaitForSeconds(3.2f);
            director.ResetWall();
            yield return new WaitForSeconds(1.0f);

            // Take 2: slow motion from the release, with a push-in toward the wall.
            _launched = _impacted = false;
            StartCoroutine(director.CastOnce());
            while (!_launched) yield return null;
            SetScale(slowScale);
            StartCoroutine(Push(pushIn, 2.2f));
            while (!_impacted) yield return null;
            yield return new WaitForSeconds(2.4f);
            for (float t = 0; t < 1f; t += Time.unscaledDeltaTime / 0.6f)
            {
                SetScale(Mathf.Lerp(slowScale, 1f, t));
                yield return null;
            }
            SetScale(1f);
            StartCoroutine(Push(Vector3.zero, 1.5f));
            yield return new WaitForSeconds(2.5f);
            Finished = true;
        }

        void LateUpdate() => AudioLog.Sample();

        void SetScale(float s)
        {
            Time.timeScale = s;
            Time.fixedDeltaTime = _baseFixedDelta * s;
        }

        IEnumerator Push(Vector3 target, float duration)
        {
            if (!cameraRig) yield break;
            var from = cameraRig.offset;
            for (float t = 0; t < duration; t += Time.deltaTime)
            {
                float k = Mathf.SmoothStep(0, 1, t / duration);
                cameraRig.offset = Vector3.Lerp(from, target, k);
                yield return null;
            }
            cameraRig.offset = target;
        }
    }
}
