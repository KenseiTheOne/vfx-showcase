using System.Collections.Generic;
using System.Globalization;
using System.Text;
using UnityEngine;

namespace VfxShowcase
{
    /// <summary>
    /// Offline audio for video takes. The recorder captures frames at a constant rate however slowly the
    /// editor renders, but live audio runs in real time and drifts. While active, every playback call and the
    /// per-frame volume/pitch of each touched source are logged against the recorded frame index, so the
    /// soundtrack can be rendered afterwards in sync. Inactive outside recording: calls just play.
    /// </summary>
    public static class AudioLog
    {
        public static bool Active { get; private set; }
        static int _startFrame;
        static readonly StringBuilder Lines = new();
        static readonly Dictionary<AudioSource, int> Ids = new();
        static readonly List<AudioSource> Sources = new();

        static int Frame => Time.frameCount - _startFrame;
        static string F(float v) => v.ToString("0.####", CultureInfo.InvariantCulture);

        public static void Begin()
        {
            Active = true;
            _startFrame = Time.frameCount;
            Lines.Clear(); Ids.Clear(); Sources.Clear();
        }

        public static string End()
        {
            Active = false;
            return Lines.ToString();
        }

        static int Id(AudioSource s)
        {
            if (Ids.TryGetValue(s, out var id)) return id;
            id = Sources.Count;
            Ids[s] = id;
            Sources.Add(s);
            Lines.Append($"src {Frame} {id} {s.gameObject.name}\n");
            return id;
        }

        public static void PlayOneShot(AudioSource s, AudioClip clip, float volumeScale)
        {
            s.PlayOneShot(clip, volumeScale);
            if (Active && clip) Lines.Append($"shot {Frame} {Id(s)} {clip.name} {F(volumeScale)}\n");
        }

        public static void Play(AudioSource s)
        {
            s.Play();
            if (Active && s.clip) Lines.Append($"loop {Frame} {Id(s)} {s.clip.name}\n");
        }

        public static void Stop(AudioSource s)
        {
            s.Stop();
            if (Active) Lines.Append($"stop {Frame} {Id(s)}\n");
        }

        /// <summary>Called once per frame by the recording take: volume and pitch of every logged source.</summary>
        public static void Sample()
        {
            if (!Active) return;
            for (int i = 0; i < Sources.Count; i++)
            {
                var s = Sources[i];
                if (s) Lines.Append($"k {Frame} {i} {F(s.volume)} {F(s.pitch)}\n");
                else if (!ReferenceEquals(s, null))
                {
                    // Destroyed with its GameObject: everything it was playing is cut.
                    Lines.Append($"gone {Frame} {i}\n");
                    Sources[i] = null;
                }
            }
        }
    }
}
