using UnrealBuildTool;
public class GameAgents : ModuleRules
{
    public GameAgents(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new string[] {"Core", "CoreUObject", "Engine"});
    }
}
