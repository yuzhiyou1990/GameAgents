using UnrealBuildTool;
public class GameAgentsTarget : TargetRules
{
    public GameAgentsTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Game;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        ExtraModuleNames.Add("GameAgents");
    }
}
