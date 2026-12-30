import unreal
if not unreal.EditorAssetLibrary.does_asset_exist("/Game/Maps/Main"):
    subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not subsystem.new_level("/Game/Maps/Main"):
        raise RuntimeError("Cannot create Main map")
    if not subsystem.save_current_level():
        raise RuntimeError("Cannot save Main map")
unreal.log("GAMEAGENTS_MAP_OK")
