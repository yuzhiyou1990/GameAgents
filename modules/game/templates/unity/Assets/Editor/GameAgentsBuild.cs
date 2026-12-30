using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

public static class GameAgentsBuild
{
    [Serializable] private class GameMetadata { public string title = "GameAgents", version = "0.1.0"; }
    private const string MainScene = "Assets/Scenes/Main.unity";

    [MenuItem("GameAgents/Verify Project")]
    public static void Verify()
    {
        if (AssetDatabase.LoadAssetAtPath<SceneAsset>(MainScene) == null)
            throw new Exception("Missing " + MainScene);
        if (AssetDatabase.LoadAssetAtPath<MonoScript>("Assets/Scripts/GameAgentsGame.cs") == null)
            throw new Exception("Missing GameAgents bridge component");
        Debug.Log("GAMEAGENTS_COMPILE_OK");
    }

    private static string Arg(string name)
    {
        var args = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(args, name);
        if (i < 0 || i + 1 >= args.Length) throw new Exception("Missing " + name);
        return Path.GetFullPath(args[i+1]);
    }

    public static void BuildWebGL()
    {
        Verify();
        if (EditorUserBuildSettings.activeBuildTarget != BuildTarget.WebGL)
            throw new Exception("Start editor with -buildTarget WebGL");
        PlayerSettings.WebGL.template = "PROJECT:GameAgents";
        PlayerSettings.WebGL.compressionFormat = WebGLCompressionFormat.Disabled;
        PlayerSettings.WebGL.threadsSupport = false;
        Build(BuildTarget.WebGL, Arg("-gaBuildPath"));
    }

    public static void BuildDesktop()
    {
        Verify();
        var target = EditorUserBuildSettings.activeBuildTarget;
        if (target != BuildTarget.StandaloneOSX && target != BuildTarget.StandaloneWindows64 && target != BuildTarget.StandaloneLinux64)
            throw new Exception("Select a standalone desktop target");
        Build(target, Arg("-gaBuildPath"));
    }

    private static void Build(BuildTarget target, string path)
    {
        // Host game.json is canonical; do not hard-code a game's display title.
        string metadata = Path.GetFullPath(Path.Combine(Application.dataPath, "..", "..", "game.json"));
        var game = JsonUtility.FromJson<GameMetadata>(File.ReadAllText(metadata));
        if (!string.IsNullOrWhiteSpace(game.title)) PlayerSettings.productName = game.title;
        PlayerSettings.companyName = "GameAgents";
        if (!string.IsNullOrWhiteSpace(game.version)) PlayerSettings.bundleVersion = game.version;
        string[] scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
        if (scenes.Length == 0) throw new Exception("No enabled build scenes");
        var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
            scenes = scenes, locationPathName = path, target = target, options = BuildOptions.None
        });
        if (report.summary.result != BuildResult.Succeeded)
            throw new Exception("Build failed: " + report.summary.result + ", errors: " + report.summary.totalErrors);
        Debug.Log("GAMEAGENTS_BUILD_OK " + report.summary.totalSize);
    }
}
