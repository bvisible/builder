<!-- //// Neoffice — added file (no upstream equivalent): one information or legal page, written without the canvas. -->
<template>
	<div>
		<p v-if="problem" class="nse-problem" role="alert">{{ problem }}</p>
		<p v-if="!page" class="nse-wait">{{ __("Loading…") }}</p>

		<template v-else>
			<div class="nse-toolbar">
				<a v-if="page.published" class="nse-button" :href="`/${page.route}`" target="_blank" rel="noopener">
					{{ __("See the page") }}
					<Icon name="external" />
				</a>
				<button v-if="page.published" type="button" class="nse-button" :disabled="busy" @click="unpublish">
					{{ __("Take it off the site") }}
				</button>
				<button type="button" class="nse-button" :disabled="!dirty || busy" @click="save">
					<Icon v-if="!dirty" name="check" />
					{{ dirty ? __("Save") : __("Saved") }}
				</button>
				<button type="button" class="nse-button nse-button-ink" :disabled="busy || upToDate" @click="publish">
					{{ __("Publish the page") }}
				</button>
			</div>

			<div class="nse-columns">
				<section class="nse-page">
					<button type="button" class="nse-textbutton nse-back" @click="navigate(pathFor('pages'))">
						← {{ __("All the pages") }}
					</button>
					<label class="nse-field">
						<span class="nse-label">{{ __("Title") }}</span>
						<input v-model="values.title" class="nse-input nse-input-title" type="text" maxlength="140" />
					</label>
					<p v-if="!shownEditable" class="nse-note">
						<template v-if="values.source === 'terms'">
							{{
								__("These conditions hold formatting the simple editor would lose: change them in the ERP.")
							}}
							<a :href="`/app/terms-and-conditions/${encodeURIComponent(page.terms_name || '')}`">
								{{ __("Open them") }}
							</a>
						</template>
						<template v-else>{{ __("This page is laid out in the Builder.") }}</template>
					</p>
					<RichText v-model="shownHtml" :editable="shownEditable" />
				</section>

				<aside class="nse-side">
					<div class="nse-panel nse-side-card">
						<h3>{{ __("Status") }}</h3>
						<span class="nse-badge" :data-off="!page.published || undefined">
							{{ page.published ? __("Published", [], "Page status") : __("Draft") }}
						</span>
						<p v-if="page.has_draft" class="nse-note">{{ __("Changes not yet published.") }}</p>
					</div>

					<div v-if="page.terms" class="nse-panel nse-side-card">
						<h3>{{ __("Source of the text") }}</h3>
						<select v-model="values.source" class="nse-input" :aria-label="__('Source of the text')">
							<option value="terms">{{ __("Conditions of the ERP") }}</option>
							<option value="page">{{ __("Text of this page") }}</option>
						</select>
						<p v-if="values.source === 'terms'" class="nse-note">
							{{ __("Changing them here changes them wherever the ERP prints them, at once.") }}
						</p>
					</div>

					<div class="nse-panel nse-side-card">
						<h3>{{ __("Address") }}</h3>
						<input v-model="values.route" class="nse-input" type="text" :aria-label="__('Address')" />
					</div>

					<div class="nse-panel nse-side-card">
						<h3>{{ __("Where it appears") }}</h3>
						<p class="nse-where">
							<span>{{ __("Footer") }}</span>
							<span class="nse-badge" :data-off="!page.shown_in.includes('footer') || undefined">
								{{ footerState }}
							</span>
						</p>
						<p v-if="page.shown_in.includes('checkout')" class="nse-where">
							<span>{{ __("Online checkout") }}</span>
							<span class="nse-badge">{{ __("By itself", [], "Site editor") }}</span>
						</p>
						<button type="button" class="nse-textbutton" @click="navigate(pathFor('menus'))">
							<Icon name="plus" />
							{{ __("Add to a menu") }}
						</button>
					</div>

					<a
						v-if="page.can_design"
						class="nse-button"
						:href="`/builder/page/${page.name}`"
						target="_blank"
						rel="noopener">
						<Icon name="external" />
						{{ __("Lay it out in the Builder") }}
					</a>
					<LinkBox tab="pages" :element="page.name" />
				</aside>
			</div>
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import type { Call } from "./api";
import Icon from "./Icon.vue";
import LinkBox from "./LinkBox.vue";
import { pathFor } from "./paths";
import RichText from "./RichText.vue";
import { __ } from "./translate";

type Text = { html: string; editable: boolean };
type Page = {
	name: string;
	title: string;
	route: string;
	legal_type: string;
	published: number;
	has_draft: boolean;
	source: "terms" | "page";
	terms_name: string | null;
	html: string;
	editable: boolean;
	page_html: string;
	terms: Text | null;
	shown_in: string[];
	can_design: boolean;
};

const props = defineProps<{ name: string; call: Call; navigate: (path: string[]) => void }>();

const page = ref<Page>();
const values = reactive({ title: "", route: "", source: "page" as "terms" | "page", terms: "", page: "" });
const busy = ref(false);
const problem = ref("");

const shownEditable = computed(() =>
	values.source === "terms"
		? !!page.value?.terms?.editable
		: !!page.value?.editable || page.value?.source === "terms",
);
const shownHtml = computed({
	get: () => (values.source === "terms" ? values.terms : values.page),
	set: (html: string) => {
		if (values.source === "terms") values.terms = html;
		else values.page = html;
	},
});
const dirty = computed(() => {
	const saved = page.value;
	if (!saved) return false;
	return (
		values.title !== saved.title ||
		values.route !== `/${saved.route}` ||
		values.source !== saved.source ||
		values.page !== saved.page_html ||
		values.terms !== (saved.terms?.html ?? "")
	);
});
// a published legal page is linked by the footer without anybody adding it
const footerState = computed(() => {
	if (!page.value?.shown_in.includes("footer")) return __("No");
	return page.value.legal_type ? __("By itself", [], "Site editor") : __("Yes");
});
const upToDate = computed(() => !!page.value?.published && !page.value.has_draft && !dirty.value);

async function attempt(work: () => Promise<void>) {
	problem.value = "";
	busy.value = true;
	try {
		await work();
	} catch (error) {
		problem.value = (error as Error).message;
	} finally {
		busy.value = false;
	}
}

async function read() {
	const found = await props.call<Page>("builder.site_editor.pages.read", { page: props.name });
	page.value = found;
	Object.assign(values, {
		title: found.title,
		route: `/${found.route}`,
		source: found.source,
		terms: found.terms?.html ?? "",
		page: found.page_html,
	});
}

/** What changed, and nothing else: an untouched text is never written again. */
function changes() {
	const saved = page.value as Page;
	const out: Record<string, string> = { source: values.source };
	if (values.title !== saved.title) out.title = values.title;
	if (values.route !== `/${saved.route}`) out.route = values.route;
	if (values.source === "page" && (values.page !== saved.page_html || saved.source !== "page"))
		out.html = values.page;
	if (values.source === "terms" && values.terms !== (saved.terms?.html ?? "")) out.html = values.terms;
	return out;
}

const write = () => props.call("builder.site_editor.pages.save", { page: props.name, values: changes() });

async function save() {
	await attempt(async () => {
		await write();
		await read();
	});
}

async function publish() {
	await attempt(async () => {
		if (dirty.value) await write();
		await props.call("builder.site_editor.pages.publish", { page: props.name });
		await read();
	});
}

async function unpublish() {
	await attempt(async () => {
		await props.call("builder.site_editor.pages.unpublish", { page: props.name });
		await read();
	});
}

onMounted(() => attempt(read));
watch(
	() => props.name,
	() => {
		page.value = undefined;
		attempt(read);
	},
);
</script>
