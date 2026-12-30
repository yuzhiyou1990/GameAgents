using System;
using System.IO;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Scripting;

[Preserve]
public sealed class GameAgentsGame : MonoBehaviour
{
    [Serializable] private class Snapshot
    {
        public string scene = "menu", version;
        public bool paused;
        public int seed = 1;
    }

    [Serializable] private class Checks { public bool ready, start, pause, resume, reset; }
    [Serializable] private class Receipt { public bool ok; public Checks checks = new Checks(); }
    private readonly Snapshot state = new Snapshot();
#if UNITY_WEBGL && !UNITY_EDITOR
    [DllImport("__Internal")] private static extern void GA_Publish(string json);
#endif

    private void Start()
    {
        if (!Camera.main)
        {
            var camera = new GameObject("Main Camera").AddComponent<Camera>();
            camera.tag = "MainCamera";
            camera.transform.position = new Vector3(0, 0, -10);
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0.09f, 0.1f, 0.12f);
        }
        state.version = Application.version;
        Publish();
#if UNITY_STANDALONE && !UNITY_EDITOR
        var args = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(args, "--ga-smoke");
        if (i >= 0 && i + 1 < args.Length) Smoke(args[i + 1]);
#endif
    }

    public static TextAsset LoadData(string name) => Resources.Load<TextAsset>("GameData/" + name);

    [Preserve] public void StartGame(string ignored) => ResetGame(state.seed.ToString());
    [Preserve] public void ResetGame(string seed)
    {
        if (int.TryParse(seed, out int value)) state.seed = value;
        state.scene = "play";
        state.paused = false;
        Publish();
    }
    [Preserve] public void PauseGame(string ignored) { if (state.scene == "play") state.paused = true; Publish(); }
    [Preserve] public void ResumeGame(string ignored) { state.paused = false; Publish(); }

    private void Publish()
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        GA_Publish(JsonUtility.ToJson(state));
#endif
    }

    private void Smoke(string path)
    {
        var report = new Receipt();
        var c = report.checks;
        c.ready = Camera.main != null && state.scene == "menu";
        StartGame(""); c.start = state.scene == "play";
        PauseGame(""); c.pause = state.paused;
        ResumeGame(""); c.resume = !state.paused;
        ResetGame("7"); c.reset = state.seed == 7 && !state.paused;
        report.ok = c.ready && c.start && c.pause && c.resume && c.reset;
        File.WriteAllText(path, JsonUtility.ToJson(report));
        Application.Quit(report.ok ? 0 : 1);
    }
}
