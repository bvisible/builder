<!-- //// Neoffice — added file (no upstream equivalent): one entry of a menu, in a drawer at the right (design system
//// §6.18): its words, what it opens, whether it shows, and its direct link. -->
<template>
	<div class="nse-veil" @click.self="emit('close')">
		<form class="nse-drawer" @submit.prevent="save" @keydown.esc="emit('close')">
			<div class="nse-drawer-main">
				<p class="nse-eyebrow">{{ menuTitle }}</p>
				<h2 class="nse-drawer-title">{{ values.title || __("New entry") }}</h2>

				<label class="nse-field">
					<span class="nse-label">{{ __("Label") }}</span>
					<input ref="first" v-model="values.title" class="nse-input" type="text" maxlength="140" />
				</label>

				<div class="nse-field">
					<span class="nse-label">{{ __("Opens") }}</span>
					<LinkPicker v-model="link" :call="call" :site="site" />
				</div>

				<p v-if="problem" class="nse-problem" role="alert">{{ problem }}</p>

				<button v-if="entry && !sure" type="button" class="nse-textbutton nse-remove" @click="sure = true">
					{{ __("Remove this entry") }}
				</button>
				<div v-if="entry && sure" class="nse-confirm" role="group" :aria-label="__('Remove this entry')">
					<p class="nse-confirm-text">{{ __("Remove it and what is under it?") }}</p>
					<div class="nse-confirm-actions">
						<button type="button" class="nse-button nse-button-ink" :disabled="busy" @click="remove">
							{{ __("Remove") }}
						</button>
						<button type="button" class="nse-button" @click="sure = false">{{ __("Cancel") }}</button>
					</div>
				</div>
			</div>

			<aside class="nse-drawer-side">
				<button
					type="button"
					class="nse-iconbutton nse-drawer-close"
					:aria-label="__('Close')"
					@click="emit('close')">
					<Icon name="close" />
				</button>
				<label class="nse-switch">
					<span>{{ __("Shown on the site") }}</span>
					<input v-model="shown" type="checkbox" role="switch" />
				</label>
				<label class="nse-switch">
					<span>{{ __("Open in a new tab") }}</span>
					<input v-model="newTab" type="checkbox" role="switch" />
				</label>
				<div v-if="entry" class="nse-field">
					<span class="nse-label">{{ __("Direct link to this entry") }}</span>
					<LinkBox tab="menus" :element="`${menu}/${entry.name}`" />
				</div>
				<div class="nse-drawer-actions">
					<button type="submit" class="nse-button nse-button-ink" :disabled="busy">
						{{ __("Save the entry") }}
						<kbd>↵</kbd>
					</button>
					<button type="button" class="nse-button" @click="emit('close')">
						{{ __("Cancel") }}
						<kbd>Esc</kbd>
					</button>
				</div>
			</aside>
		</form>
	</div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, reactive, ref, watch } from "vue";
import type { Call } from "./api";
import Icon from "./Icon.vue";
import LinkBox from "./LinkBox.vue";
import LinkPicker, { type Link } from "./LinkPicker.vue";
import type { Entry } from "./model";
import { __ } from "./translate";

const props = defineProps<{
	menu: string;
	menuTitle: string;
	parent: string;
	entry: Entry | null;
	site: string;
	call: Call;
}>();
const emit = defineEmits<{ close: []; saved: [] }>();

const values = reactive({ title: props.entry?.title ?? "" });
const link = ref<Link>({
	link_type: props.entry?.link_type ?? "",
	link_value: props.entry?.link_value ?? null,
	link_url: props.entry?.link_url ?? null,
	link_label: props.entry?.link_label ?? "",
	with_branch: props.entry?.with_branch ?? 0,
});
const shown = ref(props.entry ? !!props.entry.enabled : true);
const newTab = ref(!!props.entry?.open_in_new_tab);
const busy = ref(false);
const sure = ref(false);
const problem = ref("");
const first = ref<HTMLInputElement>();

async function run(method: string, args: Record<string, unknown>) {
	busy.value = true;
	problem.value = "";
	try {
		await props.call(`builder.site_editor.menus.${method}`, args);
		emit("saved");
	} catch (error) {
		problem.value = (error as Error).message;
		// the button that was pressed lost the focus while it was off: Escape would no longer reach the drawer
		await nextTick();
		first.value?.focus();
	} finally {
		busy.value = false;
	}
}

watch([() => values.title, link], () => (problem.value = ""));

function save() {
	const { link_type, link_value, link_url, with_branch } = link.value;
	run("save_entry", {
		menu: props.menu,
		parent: props.parent,
		name: props.entry?.name ?? null,
		values: {
			title: values.title,
			enabled: shown.value ? 1 : 0,
			open_in_new_tab: newTab.value ? 1 : 0,
			link_type,
			link_value,
			link_url,
			with_branch,
		},
	});
}

// the question is asked once, with its two answers: an entry may carry others with it
function remove() {
	run("delete_entry", { menu: props.menu, name: props.entry?.name });
}

onMounted(async () => {
	await nextTick();
	first.value?.focus();
});
</script>
