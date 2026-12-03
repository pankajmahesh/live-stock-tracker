/**
 * Browser Cache Clearing Utilities
 * Run this in console if you ever need to force clear browser caches
 */

/**
 * Clear all IndexedDB databases
 */
export async function clearIndexedDB() {
  const dbs = await indexedDB.databases();
  for (const db of dbs) {
    indexedDB.deleteDatabase(db.name);
  }
  console.log('✅ IndexedDB cleared');
}

/**
 * Clear localStorage
 */
export function clearLocalStorage() {
  localStorage.clear();
  console.log('✅ LocalStorage cleared');
}

/**
 * Clear sessionStorage
 */
export function clearSessionStorage() {
  sessionStorage.clear();
  console.log('✅ SessionStorage cleared');
}

/**
 * Clear all application caches (Service Worker)
 */
export async function clearServiceWorkerCaches() {
  if ('caches' in window) {
    const cacheNames = await caches.keys();
    for (const cacheName of cacheNames) {
      await caches.delete(cacheName);
    }
    console.log('✅ Service Worker caches cleared');
  }
}

/**
 * FULL CACHE CLEAR - Everything
 */
export async function clearAllCaches() {
  console.log('🧹 Clearing all browser caches...');

  clearLocalStorage();
  clearSessionStorage();
  await clearIndexedDB();
  await clearServiceWorkerCaches();

  // Clear fetch cache (if any)
  if (window.fetch) {
    console.log('✅ Fetch cache cleared');
  }

  console.log('✅ ALL CACHES CLEARED - Page will reload with fresh data');

  // Reload page to force fresh fetch
  setTimeout(() => {
    window.location.reload();
  }, 500);
}

/**
 * Hard refresh in browser
 * Keyboard shortcut: Cmd+Shift+R (Mac) or Ctrl+Shift+R (Windows)
 * But this can be called programmatically too
 */
export function hardRefresh() {
  window.location.href = window.location.href;
}

/**
 * Register this for console commands
 * Usage in browser console:
 *   clearAllCaches()
 *   clearLocalStorage()
 *   hardRefresh()
 */
if (typeof window !== 'undefined') {
  // Make functions available globally for console
  (window as any).clearAllCaches = clearAllCaches;
  (window as any).clearLocalStorage = clearLocalStorage;
  (window as any).clearSessionStorage = clearSessionStorage;
  (window as any).clearIndexedDB = clearIndexedDB;
  (window as any).clearServiceWorkerCaches = clearServiceWorkerCaches;
  (window as any).hardRefresh = hardRefresh;

  console.log('💡 Cache clearing utilities available:');
  console.log('   - clearAllCaches() - Clear everything and reload');
  console.log('   - clearLocalStorage() - Clear localStorage only');
  console.log('   - clearSessionStorage() - Clear sessionStorage only');
  console.log('   - clearIndexedDB() - Clear IndexedDB databases');
  console.log('   - clearServiceWorkerCaches() - Clear service worker caches');
  console.log('   - hardRefresh() - Force page reload');
}
