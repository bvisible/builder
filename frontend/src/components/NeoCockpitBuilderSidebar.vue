<!-- //// Neoffice — added file (no upstream equivalent): the Studio's own sidebar rendered inside the
     //// cockpit, with DashboardSidebar as fallback. Neoffice-only chrome. First commit 575f427e 2026-06-13. -->
<template>
	<DashboardSidebar v-if="failed" />
	<template v-else>
		<NeoCockpitBridge
			:surface-app="surfaceApp"
			:context-nav="contextNav"
			:navigate="navigate"
			@failed="failed = true"
		/>
		<!-- the fallback DashboardSidebar mounts its own, so only here -->
		<MediaLibrary v-model="showMedia" />
		<ThemeDialog v-model="showTheme" />
	</template>
</template>

<script setup lang="ts">
import { __ } from "@/translation";
/**
 * Builder flavor of the shared Neoffice chrome (NeoCockpit). Maps the
 * dashboard sidebar nav (All Pages / Settings / Folders) into contextNav;
 * the native DashboardSidebar stays as an automatic fallback. Only the
 * dashboard (page list) gets the cockpit — the full-screen page editor is
 * left untouched. Recipe: neoffice ADR-015.
 */
import { dashboardItems } from "@/components/DashboardItems";
import DashboardSidebar from "@/components/DashboardSidebar.vue";
import NeoCockpitBridge from "@/components/NeoCockpitBridge.vue";

import builderProjectFolder from "@/data/builderProjectFolder";
import useBuilderStore from "@/stores/builderStore";
import { startSiteCreation } from "@/composables/useSiteCreation";
import { useDashboardState } from "@/composables/useDashboardState";
import { useRoute, useRouter } from "vue-router";
import { computed, defineAsyncComponent, ref } from "vue";

// loaded on demand: most visits never open them
const MediaLibrary = defineAsyncComponent(() => import("@/components/MediaLibrary.vue"));
const ThemeDialog = defineAsyncComponent(() => import("@/components/ThemeDialog.vue"));

const router = useRouter();
const route = useRoute();
const builderStore = useBuilderStore();
const { showSettingsDialog, settingsTab } = useDashboardState();
const failed = ref(false);
const showMedia = ref(false);
const showTheme = ref(false);

const surfaceApp = {
	name: "builder",
	title: "Builder",
	logo: "/builder_logo.png",
};

function navigate(r: string) {
	if (!r) return;
	if (r.startsWith("/app") || r.startsWith("http")) window.location.href = r;
	else router.push(r);
}

const contextNav = computed(() => {
	const folders = (builderProjectFolder.data || []).map(
		(p: { folder_name: string }) => ({
			label: p.folder_name,
			icon: "lucide-folder",
			active: !route.params.item && builderStore.activeFolder === p.folder_name,
			onClick: () => {
				builderStore.activeFolder = p.folder_name;
				if (route.params.item) router.push({ name: "home" });
			},
		})
	);
	return [
		{
			items: [
				{
					label: __("All Pages"),
					icon: "lucide-files",
					active: !builderStore.activeFolder && !route.params.item,
					onClick: () => {
						builderStore.activeFolder = "";
						if (route.params.item) router.push({ name: "home" });
					},
				},
				// the views an editor plugin adds beside All Pages (dashboardItems), as upstream's sidebar
				// lists them; the cockpit only draws lucide class names, so a component icon gets the plugin one
				...dashboardItems.visible.value.map((item) => ({
					label: item.label,
					icon: typeof item.icon === "string" ? item.icon : "lucide-puzzle",
					active: route.params.item === item.name,
					onClick: () => {
						router.push({ name: "dashboard-item", params: { item: item.name } });
					},
				})),
				{
					label: __("Create with AI"),
					icon: "lucide-sparkles",
					// the editor agent builds whole sites from its panel; this opens it on the
					// site's home page (or a blank draft) with the site playbook seeded
					onClick: () => {
						startSiteCreation();
					},
				},
				{
					label: __("Theme"),
					icon: "lucide-palette",
					onClick: () => {
						// colours and fonts are what a site owner touches first;
						// its own screen, not a tab three clicks into Settings
						showTheme.value = true;
					},
				},
				{
					label: __("Media"),
					icon: "lucide-image",
					onClick: () => {
						// which images the site holds, where each one is used, and
						// which links lead nowhere — none of it was visible before
						showMedia.value = true;
					},
				},
				{
					label: __("Settings"),
					icon: "lucide-settings",
					onClick: () => {
						settingsTab.value = undefined;
						showSettingsDialog.value = true;
					},
				},
			],
		},
		folders.length ? { label: __("Folders"), items: folders } : null,
	].filter(Boolean);
});
</script>
