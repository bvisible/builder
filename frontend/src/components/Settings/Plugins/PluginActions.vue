<template>
	<div class="flex w-full min-w-0 items-center gap-2">
		<!-- //// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only -->
		<Button
			v-if="canOpen"
			variant="solid"
			size="sm"
			icon-left="lucide-panel-right"
			:label="__('Open')"
			@click="emit('open')" />
		<!-- //// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only -->
		<Button
			v-else-if="canEnable"
			variant="solid"
			size="sm"
			icon-left="lucide-power"
			:label="__('Enable')"
			:disabled="working"
			@click="emit('setEnabled', true)" />

		<span v-if="moreActions.length" class="ml-auto inline-flex shrink-0">
			<Dropdown :options="moreActions" align="end">
				<template #trigger>
					<!-- //// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only -->
					<Button
						variant="ghost"
						size="sm"
						icon="lucide-more-horizontal"
						:disabled="working"
						:aria-label="__('More plugin actions')" />
				</template>
			</Dropdown>
		</span>
	</div>
</template>

<script setup lang="ts">
//// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only
import { __ } from "@/translation";
import { Button, Dropdown, type DropdownOptions } from "frappe-ui";
import { computed } from "vue";

const props = defineProps<{
	canOpen: boolean;
	canManage: boolean;
	/** An app's plugin goes with the app, so it has no Uninstall. */
	canUninstall: boolean;
	enabled: boolean;
	working: boolean;
	/** Unset when the plugin has no left bar tab. */
	tabHidden?: boolean;
}>();

const emit = defineEmits<{
	open: [];
	setEnabled: [enabled: boolean];
	setTabHidden: [hidden: boolean];
	uninstall: [];
}>();

// hiding a tab is this user's own choice, so it shows for everyone; the rest changes the site
const tabActions = computed<DropdownOptions>(() =>
	props.tabHidden === undefined
		? []
		: [
				{
					//// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only
					label: props.tabHidden ? __("Show in left bar") : __("Hide from left bar"),
					icon: props.tabHidden ? "lucide-eye" : "lucide-eye-off",
					onClick: () => emit("setTabHidden", !props.tabHidden),
				},
			],
);

// a disabled plugin has nothing to open, so Enable takes the button's place
const canEnable = computed(() => props.canManage && !props.enabled && !props.canOpen);

const managerActions = computed<DropdownOptions>(() => {
	if (!props.canManage) return [];
	const actions: DropdownOptions = canEnable.value
		? []
		: [
				{
					//// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only
					label: props.enabled ? __("Disable") : __("Enable"),
					icon: props.enabled ? "lucide-power-off" : "lucide-power",
					onClick: () => emit("setEnabled", !props.enabled),
				},
			];
	if (props.canUninstall) {
		actions.push({
			label: __("Uninstall"), //// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only
			icon: "lucide-trash-2",
			theme: "red",
			onClick: () => emit("uninstall"),
		});
	}
	return actions;
});

const moreActions = computed<DropdownOptions>(() => [...tabActions.value, ...managerActions.value]);
</script>
