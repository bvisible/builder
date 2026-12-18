<template>
	<!-- //// Neoffice — a column under 768 px: the cockpit's phone strip on top, the view under it (upstream: a row
	     //// at every width, its sidebar hidden on a phone; 11.12) -->
	<div class="flex h-screen flex-col md:flex-row">
		<!-- //// Neoffice — the NeoCockpit chrome replaces upstream's DashboardSidebar here; the native
		     //// sidebar stays as the fallback inside NeoCockpitBuilderSidebar (575f427e). -->
		<NeoCockpitBuilderSidebar></NeoCockpitBuilderSidebar>
		<div v-if="activeItem" class="flex w-full flex-1 flex-col overflow-hidden">
			<component
				:is="activeItem.component"
				v-bind="activeItem.props?.()"
				:path="itemPath"
				:navigate="navigateItem" />
		</div>
		<!-- a dev plugin registers after the first render, so a missing item waits here instead of redirecting -->
		<div
			v-else-if="route.params.item"
			class="flex w-full flex-1 flex-col items-center justify-center gap-3 text-p-sm text-ink-gray-5">
			{{ __("This view is not available. Its plugin may be off or still loading.") }}
			<Button :label="__('Go to All Pages')" @click="router.push({ name: 'home' })" />
		</div>
		<!-- //// Neoffice — pb-10 comes with the NeoCockpit chrome (575f427e). -->
		<div v-else class="flex w-full flex-1 flex-col overflow-hidden pb-10">
			<DashboardToolbar class="sticky top-0" />
			<DashboardHead />
			<DashboardContent />
		</div>
	</div>
	<BuilderCommandPalette />
	<TemplatesDialog />
	<!-- //// Neoffice — the Settings dialog, moved out of DashboardSidebar so it survives the cockpit
	     //// replacing that sidebar; initialTab lets a cockpit entry open straight on Theme (575f427e,
	     //// 8f116e8a). -->
	<Dialog v-model="showSettingsDialog" :dismissable="false" size="5xl" bare>
		<template #default>
			<DialogTitle class="sr-only">Global Builder Settings</DialogTitle>
			<DialogDescription class="sr-only">
				Configure global settings for this builder project.
			</DialogDescription>
			<BuilderSettings
				@close="showSettingsDialog = false"
				:onlyGlobal="true"
				:initialTab="settingsTab"
				bare />
		</template>
	</Dialog>
</template>
<script setup lang="ts">
import BuilderCommandPalette from "@/components/BuilderCommandPalette.vue";
import DashboardContent from "@/components/DashboardContent.vue";
//// Neoffice — upstream imported DashboardSidebar here; it is now pulled in by
//// NeoCockpitBuilderSidebar instead (575f427e).
import DashboardHead from "@/components/DashboardHead.vue";
import { dashboardItems } from "@/components/DashboardItems";
import DashboardToolbar from "@/components/DashboardToolbar.vue";
//// Neoffice — see the template above (575f427e).
import NeoCockpitBuilderSidebar from "@/components/NeoCockpitBuilderSidebar.vue";
import TemplatesDialog from "@/components/Templates/TemplatesDialog.vue";
//// Neoffice — the shared dialog state (575f427e, 8f116e8a).
import { useDashboardState } from "@/composables/useDashboardState";
//// Neoffice — the desk workspace shortcut still lands on /builder?chat=1: it now starts the
//// site conversation in the editor agent (the modal it used to open is gone).
import { startSiteCreation } from "@/composables/useSiteCreation";
import router from "@/router";
import { __ } from "@/translation";
import { prefetchBuilderSettings, prefetchTemplateGallery } from "@/utils/prefetch";
import { shareScreen } from "@/utils/sharedScreen";
//// Neoffice — for the Settings dialog above (575f427e).
import { Dialog } from "frappe-ui";
//// Neoffice — moved here with the dialog, together with defineAsyncComponent for BuilderSettings
//// (575f427e).
import { DialogDescription, DialogTitle } from "reka-ui";
import { computed, defineAsyncComponent, onMounted } from "vue";
import { useRoute } from "vue-router";

//// Neoffice — the Settings dialog's component and state, moved here from the sidebar (575f427e)
const BuilderSettings = defineAsyncComponent(() => import("@/components/BuilderSettings.vue"));
const { showSettingsDialog, settingsTab } = useDashboardState();

const route = useRoute();
shareScreen(() => "dashboard");
const activeItem = computed(() =>
	dashboardItems.visible.value.find((item) => item.name === route.params.item),
);

const itemPath = computed(() => [route.params.path ?? []].flat());
const navigateItem = (path: string[], { replace = false } = {}) => {
	const location = { name: "dashboard-item", params: { item: route.params.item, path } };
	return replace ? router.replace(location) : router.push(location);
};

onMounted(() => {
	prefetchBuilderSettings();
	prefetchTemplateGallery();
	//// Neoffice — the ?chat= entry from the desk shortcut (see the import above).
	if (route.query.chat) startSiteCreation();
});
</script>
