<!-- //// Neoffice — added file (no upstream equivalent): mounts window.NeoCockpit (frappe-sidebar-react)
     //// around the Studio dashboard. Neoffice-only chrome; the native DashboardSidebar stays as the
     //// fallback. First commit 575f427e 2026-06-13. -->
<template>
  <div
    ref="host"
    class="neocockpit-host w-full md:w-auto md:h-full md:flex-shrink-0"
  />
</template>

<script setup>
/**
 * NeoCockpitBridge — mounts the shared Neoffice chrome (React IIFE bundle,
 * React inlined — no dependency added to this Vue app) in place of the
 * native frappe-ui Sidebar.
 *
 * Generic recipe for every standalone Vue surface (Drive / LMS / Helpdesk /
 * CRM): copy this file, adapt the `contextNav` mapping to the app's own
 * sidebar items, pass the app identity via `surfaceApp`. Everything else
 * (module switcher, NORA, synk, mail, notifications, help, responsive
 * ladder) comes from the component for free.
 *
 * Boot: fetched once from neoffice_theme.cockpit_boot.get_cockpit_boot —
 * no www controller change in the host app.
 */
import { ref, onMounted, onUnmounted, watch } from "vue"

const props = defineProps({
  /** {name, title, logo} — how this app appears in the module switcher */
  surfaceApp: { type: Object, required: true },
  /** [{label?, items: [{label, icon, route|onClick, active, badge}]}] */
  contextNav: { type: Array, default: () => [] },
  /** {label, sub, percent, onClick} — e.g. Drive storage */
  contextFooter: { type: Object, default: null },
  /** SPA-internal navigation (vue-router push). /app/* falls back to a
   *  full page load automatically. */
  navigate: { type: Function, required: true },
  /** Open the app's own search overlay from the cockpit search bar. */
  onSearch: { type: Function, default: null },
  /** Keyboard hint shown in the search bar (the app's native shortcut). */
  searchKbd: { type: String, default: "" },
})

// Under 768 px the cockpit draws its phone strip (menu, search) and its drawer, as on the desk and in Drive
// (drive 0e450731): the host's `hidden sm:block` hid them under 640 px and left the dashboard without any way to
// move (11.12); the host now takes the full width on a phone and the parent row turns into a column.
const host = ref(null)
//// Neoffice — the cockpit is served by neoffice_theme, not by our Frappe fork: on a stock Frappe 16 the fork's copy
//// does not exist and the app fell back to its native sidebar (neoffice-maintenance#3262).
const BUNDLE = "/assets/neoffice_theme/js/lib/neocockpit.global.js"
let mounted = false

function bundleUrl() {
  // cache-bust with the server build version (the asset has no hash of its own)
  const v = window.frappe?.boot?.cockpit_bundle_version || window.frappe?.boot?.assets_version || "1"
  return `${BUNDLE}?v=${encodeURIComponent(v)}`
}

function loadBundle() {
  return new Promise((resolve, reject) => {
    if (window.NeoCockpit && window.NeoCockpit.mount) return resolve()
    const existing = document.querySelector(`script[src^="${BUNDLE}"]`)
    if (existing) {
      existing.addEventListener("load", () => resolve())
      existing.addEventListener("error", reject)
      return
    }
    const s = document.createElement("script")
    s.src = bundleUrl()
    s.onload = () => resolve()
    s.onerror = () => reject(new Error("neocockpit bundle failed to load"))
    document.head.appendChild(s)
  })
}

async function loadBoot() {
  if (window.frappe?.boot?.app_data) return
  const r = await fetch(
    "/api/method/neoffice_theme.cockpit_boot.get_cockpit_boot",
    { credentials: "include", headers: { "X-Frappe-Site-Name": window.location.hostname } }
  )
  if (!r.ok) throw new Error("cockpit boot fetch failed: " + r.status)
  const boot = (await r.json()).message || {}
  window.frappe = window.frappe || {}
  window.frappe.boot = { ...(window.frappe.boot || {}), ...boot }
}

// On a phone the cockpit closes its drawer when one of its own entries is picked, but not when it hands an entry
// of the app's menu (contextNav) or a route back to us: the page changed under a drawer that stayed open (11.12).
// The drawer's veil is the cockpit's one way to close it from outside: its click sets the drawer shut.
function closeDrawer() {
  host.value?.querySelector(".nc-overlay.open")?.click()
}
function closingDrawer(nav) {
  return (nav || []).map((section) =>
    section && {
      ...section,
      items: (section.items || []).map((item) =>
        item.onClick
          ? { ...item, onClick: (...args) => { closeDrawer(); return item.onClick(...args) } }
          : item
      ),
    }
  )
}

function render() {
  if (!host.value || !window.NeoCockpit?.mount) return
  // frame the whole app row: warm page bg + 8px gutter, siblings become
  // the floating rounded panel (cockpit.css .nc-frame-host, desktop only)
  host.value.parentElement?.classList.add("nc-frame-host")
  window.NeoCockpit.mount(host.value, {
    env: "spa",
    layout: "sidebar",
    surfaceApp: props.surfaceApp,
    contextNav: closingDrawer(props.contextNav),
    contextFooter: props.contextFooter,
    onSearch: props.onSearch || undefined,
    searchKbd: props.searchKbd || undefined,
    onNavigate: (route) => {
      if (!route) return
      closeDrawer()
      if (route.startsWith("/app") || route.startsWith("http")) {
        window.location.href = route
      } else {
        props.navigate(route)
      }
    },
  })
  mounted = true
}

onMounted(async () => {
  try {
    await loadBoot()
    if (window.frappe?.boot?.neoffice_cockpit_disable) return
    await loadBundle()
    render()
  } catch (e) {
    // never break the host app over chrome — the native sidebar fallback
    // is handled by the parent (v-if on bridgeFailed)
    console.warn("[neocockpit] bridge failed, keeping native sidebar", e)
    emitFailed()
  }
})

const emit = defineEmits(["failed"])
function emitFailed() {
  emit("failed")
}

// live updates: route changes (active flags) + badge/teams refreshes
watch(
  () => [props.contextNav, props.contextFooter],
  () => {
    if (mounted) render()
  },
  { deep: true }
)

onUnmounted(() => {
  if (host.value && window.NeoCockpit?.unmount) {
    host.value.parentElement?.classList.remove("nc-frame-host")
    window.NeoCockpit.unmount(host.value)
  }
})
</script>
