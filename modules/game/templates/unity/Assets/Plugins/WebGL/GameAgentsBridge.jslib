mergeInto(LibraryManager.library, {
  GA_Publish: function (ptr) {
    if (typeof window.GameAgentsUpdateState === 'function') {
      window.GameAgentsUpdateState(UTF8ToString(ptr));
    }
  }
});
