using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.LowLevel;
using UnityEngine.PlayerLoop;
using Object = UnityEngine.Object;

namespace VfxShowcase.EditorTools
{
    /// <summary>
    /// VfxShowcase/Capture GIF Frames: plays the showcase at a fixed time step and writes PNG frame
    /// sequences, one folder per clip, to be encoded into the README GIFs (Docs/gifs):
    ///   showcase  - one full cycle of the demo loop from the scene camera;
    ///   explosion - the impact from a camera close to the wall, starting at the fireball's release;
    ///   explosion_slowmo - the same impact at 0.25x time scale, the showcase's own slow-motion setting;
    ///   fireball  - the fireball alone: charge-up, then a flight followed by a tracking camera.
    ///
    /// Batch mode (needs a graphics device, so no -nographics):
    ///   Unity -batchmode -projectPath . -executeMethod VfxShowcase.EditorTools.ShowcaseGifCapture.Run
    ///         -gifOut DIR [-gifClips showcase,explosion,explosion_slowmo,fireball] [-gifFps 25] [-gifSubsteps 2] [-gifSize 1440x810]
    ///
    /// The game runs at fps * substeps frames per second of game time and every substeps-th frame is saved,
    /// so a sequence played back at -gifFps keeps the real timing of the effect.
    ///
    /// Encoding (gifski): gifski --fps 25 -W 800 -Q 100 -o Docs/gifs/CLIP.gif DIR/CLIP/frame_*.png
    /// </summary>
    [InitializeOnLoad]
    public static class ShowcaseGifCapture
    {
        const string ScenePath = "Assets/VfxShowcase/Scenes/VfxShowcase.unity";
        const string PendingKey = "VfxShowcase.GifCapturePending";
        const double TimeoutSeconds = 900;

        static readonly string[] AllClips = { "showcase", "explosion", "explosion_slowmo", "fireball" };

        // Explosion clips: camera near the wall, framing the whole blast. Lead and tail are game seconds
        // recorded before and after the impact; a lead longer than the flight starts at the release.
        static readonly Vector3 ExplosionCamera = new(5.2f, 2.0f, -0.4f);
        static readonly Vector3 ExplosionLookAt = new(0.1f, 1.75f, 7.2f);
        const float ExplosionLead = 1f, ExplosionTail = 3.6f;
        const float SlowMotionScale = 0.25f, SlowMotionLead = 0.15f, SlowMotionTail = 1.2f;

        // Fireball clip: flies along +X over an empty part of the floor, seen from above so that only the
        // floor is behind it. The camera follows the fireball, then brakes and lets it leave the frame;
        // it travels a whole number of 5 m floor tiles, so the last frame shows the same floor as the
        // first and the GIF loops cleanly.
        static readonly Vector3 FireballStart = new(-9f, 1.35f, 10.5f);
        static readonly Vector3 FireballCameraOffset = new(-1.0f, 1.9f, -2.3f);
        static readonly Vector3 FireballLookOffset = new(-1.0f, -0.45f, 0f);
        const float FireballFlight = 26f;
        const float FireballCameraTravel = 20f;
        const float FireballCameraBrake = 4f;
        const float FireballLeadIn = 0.2f;
        const float FireballTail = 0.2f;

        static string _outDir;
        static string[] _clips;
        static int _fps, _substeps, _width, _height;

        static ShowcaseDirector _director;
        static CameraDrift _drift;
        static Camera _camera;
        static RenderTexture _target;
        static Texture2D _readback;

        static string _clipDir;
        static int _clipTick, _clipFrames;
        static bool _recording, _hooked, _prevAsyncShaders;
        static float _baseFixedDelta;
        static double _startedAt;

        static ShowcaseGifCapture() => EditorApplication.playModeStateChanged += OnPlayModeChanged;

        [MenuItem("VfxShowcase/Capture GIF Frames")]
        public static void Run()
        {
            if (EditorApplication.isPlaying) { Debug.LogWarning("[GifCapture] Exit Play mode first."); return; }
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            EditorSceneManager.OpenScene(ScenePath, OpenSceneMode.Single);
            SessionState.SetBool(PendingKey, true);
            EditorApplication.EnterPlaymode();
        }

        static void OnPlayModeChanged(PlayModeStateChange state)
        {
            if (state != PlayModeStateChange.EnteredPlayMode || !SessionState.GetBool(PendingKey, false)) return;
            SessionState.SetBool(PendingKey, false);
            try { Begin(); }
            catch (Exception e) { Debug.LogException(e); Finish(false); }
        }

        // ------------------------------------------------------------------ session

        static void Begin()
        {
            ReadArguments();
            _director = Object.FindAnyObjectByType<ShowcaseDirector>();
            _drift = Object.FindAnyObjectByType<CameraDrift>();
            _camera = Camera.main;
            if (!_director || !_drift || !_camera) throw new Exception("Showcase scene objects not found - rebuild the scene");

            _target = new RenderTexture(_width, _height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
            _readback = new Texture2D(_width, _height, TextureFormat.RGB24, false);

            // Shader variants must be ready on first use: an async placeholder would end up in the frames.
            _prevAsyncShaders = ShaderUtil.allowAsyncCompilation;
            ShaderUtil.allowAsyncCompilation = false;

            Time.captureDeltaTime = 1f / (_fps * _substeps);
            _baseFixedDelta = Time.fixedDeltaTime;
            _director.autoLoop = false; // each clip drives the cast itself
            _startedAt = EditorApplication.timeSinceStartup;
            EditorApplication.update += Watchdog;
            HookEndOfFrame(true);
            _director.StartCoroutine(RunClips());
            Debug.Log($"[GifCapture] {string.Join(",", _clips)} -> {_outDir} ({_width}x{_height}, {_fps} fps x{_substeps})");
        }

        static void ReadArguments()
        {
            string project = Path.GetDirectoryName(Application.dataPath)!;
            _outDir = Path.GetFullPath(Argument("-gifOut") ?? Path.Combine(project, "Recordings", "GifFrames"));
            _clips = (Argument("-gifClips") ?? string.Join(",", AllClips)).Split(',', StringSplitOptions.RemoveEmptyEntries);
            _fps = int.Parse(Argument("-gifFps") ?? "25", CultureInfo.InvariantCulture);
            _substeps = int.Parse(Argument("-gifSubsteps") ?? "2", CultureInfo.InvariantCulture);
            var size = (Argument("-gifSize") ?? "1440x810").Split('x');
            _width = int.Parse(size[0], CultureInfo.InvariantCulture);
            _height = int.Parse(size[1], CultureInfo.InvariantCulture);
            var unknown = _clips.Except(AllClips).ToArray();
            if (unknown.Length > 0) throw new Exception("Unknown clip: " + string.Join(",", unknown));
        }

        static string Argument(string name)
        {
            var args = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(args, name);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
        }

        static void Finish(bool ok)
        {
            _recording = false;
            EditorApplication.update -= Watchdog;
            HookEndOfFrame(false);
            Time.captureDeltaTime = 0;
            if (_baseFixedDelta > 0) SetTimeScale(1f);
            ShaderUtil.allowAsyncCompilation = _prevAsyncShaders;
            if (_camera) _camera.targetTexture = null;
            if (_target) Object.DestroyImmediate(_target);
            if (_readback) Object.DestroyImmediate(_readback);
            Debug.Log(ok ? "[GifCapture] done: " + _outDir : "[GifCapture] FAILED");
            if (Application.isBatchMode) EditorApplication.Exit(ok ? 0 : 1);
            else EditorApplication.ExitPlaymode();
        }

        // A clip that stops advancing (an exception inside the coroutine, a cast that never lands)
        // must not leave a batch-mode editor running forever.
        static void Watchdog()
        {
            if (EditorApplication.timeSinceStartup - _startedAt < TimeoutSeconds) return;
            Debug.LogError("[GifCapture] timed out");
            Finish(false);
        }

        // ------------------------------------------------------------------ frame capture

        // Frames are taken at the very end of the player loop, after LateUpdate (camera drift and shake) and
        // after the particle systems finished the frame. WaitForEndOfFrame is not an option: it never
        // resumes in batch mode.
        static void HookEndOfFrame(bool install)
        {
            if (install == _hooked) return;
            _hooked = install;
            var loop = PlayerLoop.GetCurrentPlayerLoop();
            for (int i = 0; i < loop.subSystemList.Length; i++)
            {
                if (loop.subSystemList[i].type != typeof(PostLateUpdate)) continue;
                var systems = new List<PlayerLoopSystem>(loop.subSystemList[i].subSystemList);
                systems.RemoveAll(s => s.type == typeof(ShowcaseGifCapture));
                if (install) systems.Add(new PlayerLoopSystem { type = typeof(ShowcaseGifCapture), updateDelegate = EndOfFrame });
                loop.subSystemList[i].subSystemList = systems.ToArray();
            }
            PlayerLoop.SetPlayerLoop(loop);
        }

        static void EndOfFrame()
        {
            if (!_recording || !_camera) return;
            if (_clipTick++ % _substeps != 0) return;

            // Rendered explicitly into an off-screen target: batch mode has no Game view to capture.
            _camera.targetTexture = _target;
            _camera.Render();
            _camera.targetTexture = null;

            var active = RenderTexture.active;
            RenderTexture.active = _target;
            _readback.ReadPixels(new Rect(0, 0, _width, _height), 0, 0, false);
            RenderTexture.active = active;
            File.WriteAllBytes(Path.Combine(_clipDir, $"frame_{_clipFrames++:0000}.png"), _readback.EncodeToPNG());
        }

        // Recording starts with the frame in which this is called.
        static void BeginClip(string name)
        {
            _clipDir = Path.Combine(_outDir, name);
            if (Directory.Exists(_clipDir)) Directory.Delete(_clipDir, true);
            Directory.CreateDirectory(_clipDir);
            _clipTick = _clipFrames = 0;
            _recording = true;
        }

        static void EndClip()
        {
            _recording = false;
            Debug.Log($"[GifCapture] {Path.GetFileName(_clipDir)}: {_clipFrames} frames, {_clipFrames / (float)_fps:0.00} s");
        }

        // ------------------------------------------------------------------ clips

        static IEnumerator RunClips()
        {
            yield return new WaitForSeconds(1f); // let the idle pose settle
            foreach (string clip in _clips)
            {
                switch (clip)
                {
                    case "showcase": yield return Showcase(); break;
                    case "explosion": yield return ExplosionCloseUp(clip, 1f, ExplosionLead, ExplosionTail); break;
                    case "explosion_slowmo": yield return ExplosionCloseUp(clip, SlowMotionScale, SlowMotionLead, SlowMotionTail); break;
                    case "fireball": yield return FireballAlone(); break;
                }
                yield return Cleanup();
            }
            Finish(true);
        }

        // Same steps as ShowcaseDirector.Loop: idle, cast, pause on the aftermath; the wall resets where the GIF loops.
        static IEnumerator Showcase()
        {
            BeginClip("showcase");
            yield return new WaitForSeconds(_director.idleBeforeCast);
            yield return _director.CastOnce();
            yield return new WaitForSeconds(_director.pauseAfterImpact);
            EndClip();
        }

        static IEnumerator ExplosionCloseUp(string name, float timeScale, float lead, float tail)
        {
            bool launched = false, impacted = false;
            void OnLaunch() => launched = true;
            void OnImpact() => impacted = true;
            _director.Launched += OnLaunch;
            _director.Impacted += OnImpact;

            PlaceCamera(ExplosionCamera, ExplosionLookAt);
            _director.StartCoroutine(_director.CastOnce());
            while (!launched) yield return null;
            SetTimeScale(timeScale); // slow motion runs from the release, as in RecordingSequence
            float flight = Vector3.Distance(_director.socket.position, _director.aimTarget.position) / _director.fireballSpeed;
            if (flight > lead) yield return new WaitForSeconds(flight - lead);
            BeginClip(name);
            while (!impacted) yield return null;
            yield return new WaitForSeconds(tail);
            EndClip();

            SetTimeScale(1f);
            _director.Launched -= OnLaunch;
            _director.Impacted -= OnImpact;
            ReleaseCamera();
        }

        // Same pairing as ShowcaseDirector.SetTimeScale: physics steps shrink with the time scale.
        static void SetTimeScale(float scale)
        {
            Time.timeScale = scale;
            Time.fixedDeltaTime = _baseFixedDelta * scale;
        }

        static IEnumerator FireballAlone()
        {
            // Nothing but the floor in the frame: no caster, no wall for the fireball to hit.
            var hidden = new List<GameObject>();
            if (_director.caster) hidden.Add(_director.caster.gameObject);
            if (_director.wallRoot) hidden.Add(_director.wallRoot.gameObject);
            foreach (var go in hidden) go.SetActive(false);

            var socket = new GameObject("CaptureSocket").transform;
            socket.position = FireballStart;
            var cameraStart = FireballStart + FireballCameraOffset;
            PlaceCamera(cameraStart, FireballStart + FireballLookOffset);
            yield return null;

            BeginClip("fireball");
            yield return new WaitForSeconds(FireballLeadIn);

            // Charge for as long as the cast animation holds the fireball in the hand.
            float charge = CastChargeSeconds();
            var ball = Object.Instantiate(_director.fireballPrefab);
            ball.BeginCharge(socket);
            for (float t = 0; t < charge; t += Time.deltaTime)
            {
                ball.SetCharge(t / charge);
                yield return null;
            }
            ball.SetCharge(1);
            float speed = _director.fireballSpeed;
            ball.Launch(Vector3.right, speed, FireballFlight, null);

            // Locked to the fireball first, then a constant deceleration that stops exactly at the full travel.
            float brakeStart = -1, brakeFrom = 0, brakeTime = 0;
            while (brakeStart < 0 || Time.time - brakeStart < brakeTime + FireballTail)
            {
                float travelled = ball.transform.position.x - FireballStart.x;
                if (brakeStart < 0 && travelled >= FireballCameraTravel - FireballCameraBrake)
                {
                    brakeStart = Time.time;
                    brakeFrom = travelled;
                    brakeTime = 2 * (FireballCameraTravel - brakeFrom) / speed;
                }
                if (brakeStart >= 0)
                {
                    float t = Mathf.Min(Time.time - brakeStart, brakeTime);
                    travelled = brakeFrom + speed * t - 0.5f * speed / brakeTime * t * t;
                }
                _drift.transform.position = cameraStart + Vector3.right * travelled;
                yield return null;
            }
            EndClip();

            Object.Destroy(socket.gameObject);
            foreach (var go in hidden) go.SetActive(true);
            ReleaseCamera();
        }

        static float CastChargeSeconds()
        {
            const float fallback = 0.6f; // what the director uses without a caster
            if (!_director.caster || !_director.caster.runtimeAnimatorController) return fallback;
            var cast = _director.caster.runtimeAnimatorController.animationClips.FirstOrDefault(c => c.name == "Cast");
            return cast ? cast.length * (_director.releaseNormalized - _director.chargeStartNormalized) : fallback;
        }

        // Removes what the clip left behind and lets the shake and the impact volume fade before the next one.
        static IEnumerator Cleanup()
        {
            foreach (var fx in Object.FindObjectsByType<Fireball>()) Object.Destroy(fx.gameObject);
            foreach (var fx in Object.FindObjectsByType<Explosion>()) Object.Destroy(fx.gameObject);
            _director.ResetWall();
            yield return new WaitForSeconds(2f);
        }

        // Fixed camera pose for a clip: the rig stops drifting, the shake on the camera itself stays.
        static void PlaceCamera(Vector3 position, Vector3 lookAt)
        {
            _drift.enabled = false;
            _drift.transform.SetPositionAndRotation(position, Quaternion.LookRotation(lookAt - position));
        }

        static void ReleaseCamera() => _drift.enabled = true;
    }
}
