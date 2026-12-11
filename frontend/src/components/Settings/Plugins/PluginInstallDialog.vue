<template>
	<!-- The install, or the first run of an app's plugin, asks the manager to trust its code, and nothing else. -->
	<Dialog
		:modelValue="open"
		size="sm"
		bare
		@update:modelValue="(value: boolean) => emit('update:open', value)">
		<div class="bg-surface-elevation-2 p-5">
			<!-- //// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only -->
			<DialogTitle as="h3" class="text-md-semibold text-ink-gray-9">
				{{ action === "Install" ? __("Install {0}?", [label]) : __("Enable {0}?", [label]) }}
			</DialogTitle>
			<!-- //// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only -->
			<p class="pt-2 text-p-sm text-ink-gray-6">
				{{
					action === "Install"
						? __("A plugin can change your pages and site data. Only install plugins from sources you trust.")
						: __("A plugin can change your pages and site data. Only enable plugins from sources you trust.")
				}}
			</p>

			<div class="flex justify-end gap-2 pt-4">
				<!-- //// Neoffice — through __(): upstream 1.40 leaves the plugin screens English only -->
				<Button variant="subtle" :label="__('Cancel')" @click="emit('update:open', false)" />
				<Button variant="solid" :label="action === 'Install' ? __('Install') : __('Enable')" @click="emit('confirm')" />
			</div>
		</div>
	</Dialog>
</template>

<script setup lang="ts">
import Dialog from "@/components/Controls/Dialog.vue";
import { Button } from "frappe-ui";
import { DialogTitle } from "reka-ui";

defineProps<{ open: boolean; label: string; action: "Install" | "Enable" }>();

const emit = defineEmits<{ "update:open": [open: boolean]; confirm: [] }>();
</script>
