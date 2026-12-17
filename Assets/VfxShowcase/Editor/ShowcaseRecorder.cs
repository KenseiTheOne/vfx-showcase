using System.IO;
using UnityEditor;
using UnityEditor.Recorder;
using UnityEditor.Recorder.Encoder;
using UnityEditor.Recorder.Input;
using UnityEngine;

namespace VfxShowcase.EditorTools
{
    /// <summary>
    /// VfxShowcase/Record Video: enables the scripted take, enters Play mode, records the Game view
    /// at a constant 60 fps into Recordings/ (soundtrack logged per frame, see AudioLog), and exits Play mode
    /// when the take ends.
    /// </summary>
    [InitializeOnLoad]
    public static class ShowcaseRecorder
    {
        const string PendingKey = "VfxShowcase.RecordPending";
        public const string OutputName = "caster_fireball";
        static RecorderController _controller;

        public static string OutputPath => Path.Combine(Path.GetDirectoryName(Application.dataPath)!, "Recordings", OutputName);
        public static string LastStatus { get; private set; } = "idle";

        static ShowcaseRecorder() => EditorApplication.playModeStateChanged += OnPlayModeChanged;

        [MenuItem("VfxShowcase/Record Video")]
        public static string Record()
        {
            if (EditorApplication.isPlaying) return "already playing";
            var take = Object.FindAnyObjectByType<VfxShowcase.RecordingSequence>(FindObjectsInactive.Include);
            if (!take) return "RecordingSequence not found — rebuild the scene";
            take.enabled = true;
            SessionState.SetBool(PendingKey, true);
            LastStatus = "starting";
            EditorApplication.EnterPlaymode();
            return "recording started";
        }

        static void OnPlayModeChanged(PlayModeStateChange state)
        {
            if (state == PlayModeStateChange.EnteredPlayMode && SessionState.GetBool(PendingKey, false))
            {
                SessionState.SetBool(PendingKey, false);
                Begin();
                EditorApplication.update += Poll;
            }
            else if (state == PlayModeStateChange.EnteredEditMode)
            {
                var take = Object.FindAnyObjectByType<VfxShowcase.RecordingSequence>(FindObjectsInactive.Include);
                if (take) take.enabled = false;
            }
        }

        static void Begin()
        {
            Directory.CreateDirectory(Path.GetDirectoryName(OutputPath)!);
            var settings = ScriptableObject.CreateInstance<RecorderControllerSettings>();
            var movie = ScriptableObject.CreateInstance<MovieRecorderSettings>();
            movie.name = "Showcase";
            movie.Enabled = true;
            movie.EncoderSettings = new CoreEncoderSettings
            {
                Codec = CoreEncoderSettings.OutputCodec.MP4,
                EncodingQuality = CoreEncoderSettings.VideoEncodingQuality.High,
            };
            // Render the main camera into its own 1920x1080 target. Game View capture picked up the editor's
            // periodic repaint of the Game window at its own size: one rescaled frame every ~11, read as flicker.
            movie.ImageInputSettings = new CameraInputSettings
            {
                Source = ImageSource.MainCamera,
                OutputWidth = 1920,
                OutputHeight = 1080,
                CaptureUI = false,
            };
            // Live audio drifts when the editor renders slower than real time: the soundtrack is logged
            // per frame instead (AudioLog) and rendered offline by Art/audio/render_take.py.
            movie.AudioInputSettings.PreserveAudio = false;
            movie.OutputFile = OutputPath;
            settings.AddRecorderSettings(movie);
            settings.SetRecordModeToManual();
            settings.FrameRatePlayback = FrameRatePlayback.Constant;
            settings.FrameRate = 60f;
            settings.CapFrameRate = true;

            _controller = new RecorderController(settings);
            _controller.PrepareRecording();
            LastStatus = _controller.StartRecording() ? "recording" : "failed to start";
            VfxShowcase.AudioLog.Begin();
        }

        static void Poll()
        {
            if (!EditorApplication.isPlaying)
            {
                EditorApplication.update -= Poll;
                return;
            }
            if (!VfxShowcase.RecordingSequence.Finished) return;
            EditorApplication.update -= Poll;
            _controller?.StopRecording();
            File.WriteAllText(OutputPath + "_audio.txt", VfxShowcase.AudioLog.End());
            LastStatus = "done: " + OutputPath + ".mp4";
            EditorApplication.ExitPlaymode();
        }
    }
}
