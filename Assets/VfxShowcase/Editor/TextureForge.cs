using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace VfxShowcase.EditorTools
{
    /// <summary>Procedural textures for the showcase: tileable noise, smoke/fire atlases, masks, floor grid, brick.</summary>
    public static class TextureForge
    {
        public const string Dir = "Assets/VfxShowcase/Textures";

        public static void GenerateAll()
        {
            Directory.CreateDirectory(Dir);
            Save("T_Glow", Glow(128), false, TextureWrapMode.Clamp);
            Save("T_Smoke", PuffAtlas(256, 11, smoke: true), true, TextureWrapMode.Clamp);
            Save("T_Fire", PuffAtlas(256, 37, smoke: false), true, TextureWrapMode.Clamp);
            Save("T_Noise", OffsetNoise(256), false, TextureWrapMode.Repeat, srgb: false);
            Save("T_Ring", Ring(256), false, TextureWrapMode.Clamp, srgb: false);
            Save("T_SoftMask", SoftMask(128), false, TextureWrapMode.Clamp, srgb: false);
            Save("T_Grid", Grid(640), false, TextureWrapMode.Repeat, aniso: 8);
            Save("T_Brick", Brick(256), false, TextureWrapMode.Repeat);
            Save("T_Blackbody", BlackbodyRamp(256), false, TextureWrapMode.Clamp, srgb: false);
            AssetDatabase.Refresh();
            ConfigureFlipbook("T_FireBurst_8x8");
            ConfigureFlipbook("T_FirePuff_8x8");
        }

        /// <summary>Import settings for the simulation-baked atlases (packed data, not color).</summary>
        static void ConfigureFlipbook(string name)
        {
            string path = $"{Dir}/{name}.png";
            if (AssetImporter.GetAtPath(path) is not TextureImporter ti) return;
            ti.sRGBTexture = false;
            ti.alphaIsTransparency = false;
            ti.wrapMode = TextureWrapMode.Clamp;
            ti.maxTextureSize = 4096;
            ti.mipmapEnabled = true;
            ti.textureCompression = TextureImporterCompression.CompressedHQ;
            ti.SaveAndReimport();
        }

        /// <summary>Linear-space flame color by temperature: ember red → orange → yellow → white.</summary>
        static Texture2D BlackbodyRamp(int n)
        {
            var keys = new (float t, Color c)[]
            {
                (0.00f, new Color(0.00f, 0.00f, 0.00f)),
                (0.12f, new Color(0.22f, 0.015f, 0.0f)),
                (0.30f, new Color(0.85f, 0.12f, 0.01f)),
                (0.50f, new Color(1.00f, 0.38f, 0.05f)),
                (0.70f, new Color(1.00f, 0.66f, 0.22f)),
                (0.88f, new Color(1.00f, 0.86f, 0.55f)),
                (1.00f, new Color(1.00f, 0.97f, 0.90f)),
            };
            var px = new Color[n];
            for (int x = 0; x < n; x++)
            {
                float t = x / (n - 1f);
                int k = 0;
                while (k < keys.Length - 2 && t > keys[k + 1].t) k++;
                float u = Mathf.InverseLerp(keys[k].t, keys[k + 1].t, t);
                var c = Color.Lerp(keys[k].c, keys[k + 1].c, u);
                c.a = 1;
                px[x] = c;
            }
            var tex = new Texture2D(n, 1, TextureFormat.RGBA32, false, true);
            tex.SetPixels(px);
            tex.Apply();
            return tex;
        }

        public static Texture2D Load(string name) => AssetDatabase.LoadAssetAtPath<Texture2D>($"{Dir}/{name}.png");

        // ---------- noise ----------

        static float Hash(int x, int y, int seed)
        {
            unchecked
            {
                uint h = (uint)(x * 374761393 + y * 668265263 + seed * 1442695041);
                h = (h ^ (h >> 13)) * 1274126177u;
                h ^= h >> 16;
                return (h & 0xffffff) / (float)0xffffff;
            }
        }

        static float Value(float x, float y, int period, int seed)
        {
            int x0 = Mathf.FloorToInt(x), y0 = Mathf.FloorToInt(y);
            float fx = x - x0, fy = y - y0;
            float sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy);
            int W(int v) => ((v % period) + period) % period;
            float a = Hash(W(x0), W(y0), seed), b = Hash(W(x0 + 1), W(y0), seed);
            float c = Hash(W(x0), W(y0 + 1), seed), d = Hash(W(x0 + 1), W(y0 + 1), seed);
            return Mathf.Lerp(Mathf.Lerp(a, b, sx), Mathf.Lerp(c, d, sx), sy);
        }

        /// <summary>Tileable fBm; u, v in [0,1).</summary>
        static float Fbm(float u, float v, int basePeriod, int octaves, int seed)
        {
            float sum = 0, amp = 0.5f, norm = 0;
            int p = basePeriod;
            for (int i = 0; i < octaves; i++)
            {
                sum += amp * Value(u * p, v * p, p, seed + i * 31);
                norm += amp;
                amp *= 0.5f;
                p *= 2;
            }
            return sum / norm;
        }

        // ---------- textures ----------

        static Texture2D Glow(int n)
        {
            var px = new Color[n * n];
            for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float u = (x + 0.5f) / n * 2 - 1, v = (y + 0.5f) / n * 2 - 1;
                float r = Mathf.Sqrt(u * u + v * v);
                float a = Mathf.Exp(-r * r * 6f) * (1 - Mathf.SmoothStep(0.85f, 1f, r));
                px[y * n + x] = new Color(1, 1, 1, a);
            }
            return Make(n, n, px);
        }

        static Texture2D SoftMask(int n)
        {
            var px = new Color[n * n];
            for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float u = (x + 0.5f) / n * 2 - 1, v = (y + 0.5f) / n * 2 - 1;
                float r = Mathf.Sqrt(u * u + v * v);
                float m = 1 - Mathf.SmoothStep(0.2f, 1f, r);
                px[y * n + x] = new Color(m, m, m, 1);
            }
            return Make(n, n, px);
        }

        static Texture2D Ring(int n)
        {
            var px = new Color[n * n];
            for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float u = (x + 0.5f) / n * 2 - 1, v = (y + 0.5f) / n * 2 - 1;
                float r = Mathf.Sqrt(u * u + v * v);
                // Sharp outer front, long soft tail toward the center.
                float outer = 1 - Mathf.SmoothStep(0.86f, 0.96f, r);
                float inner = Mathf.SmoothStep(0.45f, 0.88f, r);
                float m = outer * inner;
                px[y * n + x] = new Color(m, m, m, 1);
            }
            return Make(n, n, px);
        }

        /// <summary>RG = gradient of fBm (0.5 = no offset), tileable.</summary>
        static Texture2D OffsetNoise(int n)
        {
            var h = new float[n * n];
            for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
                h[y * n + x] = Fbm((float)x / n, (float)y / n, 4, 5, 7);
            var px = new Color[n * n];
            for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float dx = h[y * n + (x + 1) % n] - h[y * n + (x - 1 + n) % n];
                float dy = h[((y + 1) % n) * n + x] - h[((y - 1 + n) % n) * n + x];
                px[y * n + x] = new Color(Mathf.Clamp01(0.5f + dx * 12f), Mathf.Clamp01(0.5f + dy * 12f), 0.5f, 1);
            }
            return Make(n, n, px);
        }

        /// <summary>2x2 atlas of billowy puffs. Smoke gets fake top-left lighting; fire gets hot cores.</summary>
        static Texture2D PuffAtlas(int cell, int seed, bool smoke)
        {
            int n = cell * 2;
            var px = new Color[n * n];
            for (int c = 0; c < 4; c++)
            {
                int ox = (c % 2) * cell, oy = (c / 2) * cell;
                int s = seed + c * 101;
                float Density(float u, float v)
                {
                    float r = Mathf.Sqrt(u * u + v * v);
                    float warp = Fbm(u * 0.5f + 0.5f, v * 0.5f + 0.5f, 3, 4, s + 5);
                    float edge = 0.62f + 0.3f * (warp - 0.5f);
                    float body = 1 - Mathf.SmoothStep(edge * 0.35f, edge, r);
                    float detail = Fbm(u * 0.5f + 0.5f + warp * 0.3f, v * 0.5f + 0.5f, 4, 5, s);
                    return Mathf.Clamp01(body * (0.35f + detail * 1.1f) - (smoke ? 0.08f : 0.18f));
                }
                for (int y = 0; y < cell; y++)
                for (int x = 0; x < cell; x++)
                {
                    float u = (x + 0.5f) / cell * 2 - 1, v = (y + 0.5f) / cell * 2 - 1;
                    float d = Density(u, v);
                    Color col;
                    if (smoke)
                    {
                        float toLight = Density(u - 0.06f, v + 0.06f);
                        float shade = Mathf.Clamp01(0.62f + (d - toLight) * 3.5f);
                        float a = Mathf.SmoothStep(0, 0.55f, d);
                        col = new Color(shade, shade, shade, a);
                    }
                    else
                    {
                        float a = Mathf.Pow(Mathf.SmoothStep(0, 0.8f, d), 1.4f);
                        float hot = Mathf.Lerp(0.55f, 1f, a);
                        col = new Color(hot, hot, hot, a);
                    }
                    px[(oy + y) * n + ox + x] = col;
                }
            }
            return Make(n, n, px);
        }

        /// <summary>One 5x5-cell tile of the showcase floor: thin minor lines, bright major border.</summary>
        static Texture2D Grid(int n)
        {
            var baseCol = new Color(0.045f, 0.048f, 0.056f);
            var minor = new Color(0.16f, 0.175f, 0.2f);
            var major = new Color(0.38f, 0.41f, 0.46f);
            int cell = n / 5;
            var px = new Color[n * n];
            for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float grain = (Fbm((float)x / n, (float)y / n, 8, 4, 3) - 0.5f) * 0.03f;
                Color c = baseCol + new Color(grain, grain, grain);
                bool majorLine = x < 4 || x >= n - 4 || y < 4 || y >= n - 4;
                bool minorLine = (x + 1) % cell < 3 || (y + 1) % cell < 3;
                if (majorLine) c = major;
                else if (minorLine) c = minor;
                c.a = 1;
                px[y * n + x] = c;
            }
            return Make(n, n, px);
        }

        static Texture2D Brick(int n)
        {
            var px = new Color[n * n];
            for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float f = Fbm((float)x / n, (float)y / n, 6, 5, 21);
                float pits = Mathf.SmoothStep(0.62f, 0.7f, Fbm((float)x / n, (float)y / n, 16, 3, 9));
                float g = Mathf.Lerp(0.7f, 1.05f, f) * (1 - pits * 0.35f);
                px[y * n + x] = new Color(g, g * 0.97f, g * 0.94f, 1);
            }
            return Make(n, n, px);
        }

        // ---------- io ----------

        static Texture2D Make(int w, int h, Color[] px)
        {
            var t = new Texture2D(w, h, TextureFormat.RGBA32, false, true);
            t.SetPixels(px);
            t.Apply();
            return t;
        }

        static void Save(string name, Texture2D tex, bool alphaIsTransparency, TextureWrapMode wrap, bool srgb = true, int aniso = 1)
        {
            string path = $"{Dir}/{name}.png";
            File.WriteAllBytes(path, tex.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(tex);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var ti = (TextureImporter)AssetImporter.GetAtPath(path);
            ti.textureType = TextureImporterType.Default;
            ti.alphaIsTransparency = alphaIsTransparency;
            ti.sRGBTexture = srgb;
            ti.wrapMode = wrap;
            // A lookup ramp must not mip or compress, or flame colors smear and band.
            bool lut = name.Contains("Blackbody");
            ti.mipmapEnabled = !lut;
            ti.anisoLevel = aniso;
            ti.textureCompression = lut ? TextureImporterCompression.Uncompressed : TextureImporterCompression.CompressedHQ;
            ti.SaveAndReimport();
        }
    }
}
