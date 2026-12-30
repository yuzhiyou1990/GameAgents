#include "GAGameMode.h"
#include "Engine/World.h"
#include "HAL/PlatformMisc.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

AGAGameMode::AGAGameMode()
{
    DefaultPawnClass = nullptr;
}

void AGAGameMode::BeginPlay()
{
    Super::BeginPlay();
    FString Report;
    if (FParse::Value(FCommandLine::Get(), TEXT("GameAgentsReport="), Report)) Smoke(Report);
}

FString AGAGameMode::DataDirectory() const
{
    return FPaths::Combine(FPaths::ProjectContentDir(), TEXT("GameData"));
}

void AGAGameMode::BeginSession(int32 Seed)
{
    bStarted = true;
    bPaused = false;
    SessionSeed = Seed;
}

void AGAGameMode::PauseSession(bool bPause)
{
    if (bStarted) bPaused = bPause;
}

void AGAGameMode::Smoke(const FString& Path)
{
    const bool Ready = GetWorld() != nullptr && !bStarted;
    BeginSession(1);
    const bool Started = bStarted;
    PauseSession(true);
    const bool Paused = bPaused;
    PauseSession(false);
    const bool Resumed = !bPaused;
    BeginSession(7);
    const bool Restarted = SessionSeed == 7 && !bPaused;
    const bool OK = Ready && Started && Paused && Resumed && Restarted;
    auto B = [](bool V) { return V ? TEXT("true") : TEXT("false"); };
    const FString Json = FString::Printf(
        TEXT("{\"ok\":%s,\"checks\":{\"ready\":%s,\"start\":%s,\"pause\":%s,\"resume\":%s,\"reset\":%s}}"),
        B(OK), B(Ready), B(Started), B(Paused), B(Resumed), B(Restarted));
    const bool Saved = FFileHelper::SaveStringToFile(Json, *Path);
    FPlatformMisc::RequestExitWithStatus(false, OK && Saved ? 0 : 1);
}
