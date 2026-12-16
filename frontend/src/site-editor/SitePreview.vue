<!-- //// Neoffice — added file (no upstream equivalent): how the header of the site reads this menu, as it is typed. It
//// draws the words and their places, not the site's theme. -->
<template>
	<div class="nse-preview">
		<p class="nse-preview-head">{{ __("Preview") }}</p>
		<div class="nse-window">
			<div class="nse-window-bar">
				<span />
				<span />
				<span />
			</div>
			<div class="nse-window-nav">
				<button
					v-for="entry in top"
					:key="entry.name"
					type="button"
					class="nse-window-link"
					:aria-current="entry.name === opened?.name ? 'true' : undefined"
					@click="chosen = entry.name">
					{{ entry.title }}
				</button>
			</div>
			<ul v-if="opened" class="nse-window-sub">
				<li v-for="child in shown(opened.children)" :key="child.name">
					{{ child.title }}
					<ul v-if="shown(child.children).length">
						<li v-for="below in shown(child.children)" :key="below.name">{{ below.title }}</li>
					</ul>
				</li>
			</ul>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { Entry } from "./model";
import { __ } from "./translate";

const props = defineProps<{ entries: Entry[] }>();
const chosen = ref("");

const shown = (entries: Entry[]) => entries.filter((entry) => entry.enabled && !entry.hidden);
const top = computed(() => shown(props.entries));
const opened = computed(
	() =>
		top.value.find((entry) => entry.name === chosen.value && shown(entry.children).length) ??
		top.value.find((entry) => shown(entry.children).length),
);
</script>
