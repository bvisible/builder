<template>
	<div
		class="relative flex h-full w-full translate-x-0 translate-y-0 cursor-pointer flex-col items-center justify-center gap-2 overflow-hidden truncate rounded-5 border border-transparent bg-surface-gray-1 p-2 pt-3"
		draggable="true">
		<!-- //// Neoffice — a wide thumbnail (the hub's blocks) takes the whole width of its card; a narrow one keeps w-14. -->
		<div class="flex h-4/5 items-center justify-center" :class="{ 'w-14': !wide, 'w-full': wide }">
			<!-- //// Neoffice — preview sizing for the block-template gallery (83b20f91). A wide thumbnail (the hub's blocks) fits its card instead of overflowing it. -->
			<img
				v-if="preview"
				:src="preview"
				alt=""
				class="pointer-events-none max-h-full max-w-full object-contain"
				style="box-shadow: rgba(60, 64, 67, 0.3) 0px 1px 2px 0px, rgba(60, 64, 67, 0.15) 0px 2px 6px 2px; border-radius: 8px;" />
			<Icon v-else-if="icon" :icon="icon" class="size-6 text-ink-gray-5" />
		</div>
		<p class="text-wrap text-center text-sm text-ink-gray-6">{{ label }}</p>
	</div>
</template>
<script setup lang="ts">
import { Icon } from "frappe-ui";
import type { Component } from "vue";

defineProps<{
	label: string;
	preview?: string;
	icon?: string | Component;
	wide?: boolean;
}>();
</script>
