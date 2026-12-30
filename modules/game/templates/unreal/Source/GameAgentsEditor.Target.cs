using UnrealBuildTool;
public class GameAgentsEditorTarget : TargetRules
{
    public GameAgentsEditorTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        ExtraModuleNames.Add("GameAgents");
    }
}
