#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GAGameMode.generated.h"

UCLASS()
class GAMEAGENTS_API AGAGameMode : public AGameModeBase
{
    GENERATED_BODY()
public:
    AGAGameMode();
    virtual void BeginPlay() override;
    UFUNCTION(BlueprintCallable, Category="GameAgents") void BeginSession(int32 Seed);
    UFUNCTION(BlueprintCallable, Category="GameAgents") void PauseSession(bool bPause);
    UFUNCTION(BlueprintPure, Category="GameAgents") FString DataDirectory() const;
private:
    bool bStarted = false;
    bool bPaused = false;
    int32 SessionSeed = 0;
    void Smoke(const FString& Path);
};
