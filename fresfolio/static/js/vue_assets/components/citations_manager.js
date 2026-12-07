const { defineComponent } = Vue;

const CitationsManager = defineComponent({
    name: 'CitationsManager',
    props: {
        modelValue: { type: Boolean, default: false }
    },
    emits: ['update:modelValue', 'get-view'],
    data() {
        return {
            projects: [],
            newDOI: "",
            newKeywords: "",
            newProjectID: null,
            newSections: "",
            isAdding: false,
            searchQuery: "",
            searchField: "all",
            searchOrder: "desc",
            isSearching: false,
            searchRequestID: 0,
            references: [],
            showEditDialog: false,
            editRef: null,
            isSavingEdit: false,
            fieldOptions: [
                { label: 'All', value: 'all' },
                { label: 'Title', value: 'title' },
                { label: 'Keywords', value: 'keywords' }
            ],
            orderOptions: [
                { label: 'Newest first', value: 'desc' },
                { label: 'Oldest first', value: 'asc' }
            ]
        };
    },
    computed: {
        projectOptions() {
            return this.projects.map(project => ({ label: project.name, value: project.id }));
        }
    },
    watch: {
        modelValue(isOpen) {
            if (isOpen) {
                this.fetchProjects();
                this.search();
            }
        },
        searchQuery() { this.search(); },
        searchField() { this.search(); },
        searchOrder() { this.search(); }
    },
    methods: {
        close() {
            this.$emit('update:modelValue', false);
        },
        notify(message, color) {
            this.$q.notify({ message: message, color: color, position: "top-right" });
        },
        postJSON(url, body) {
            return fetch(url, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body)
            });
        },
        async fetchProjects() {
            try {
                const response = await this.postJSON("/api/get-projects", {});
                if (response.ok) {
                    this.projects = await response.json();
                } else {
                    this.notify(await response.text(), 'negative');
                }
            } catch (error) {
                console.error(error);
            }
        },
        async addReference() {
            if (!this.newDOI.trim() || this.isAdding) return;
            this.isAdding = true;
            try {
                const response = await this.postJSON("/api/add-reference", {
                    "doi": this.newDOI,
                    "keywords": this.newKeywords,
                    "projectID": this.newProjectID,
                    "sections": this.newProjectID ? this.newSections : ""
                });
                if (response.ok) {
                    const data = await response.json();
                    const reference = data['reference'];
                    this.notify(data['message'] || `Added [${reference.id}] ${reference.refname}`, 'green');
                    this.newDOI = "";
                    this.newKeywords = "";
                    this.newProjectID = null;
                    this.newSections = "";
                    await this.search();
                } else {
                    this.notify(await response.text(), 'negative');
                }
            } catch (error) {
                console.error(error);
                this.notify("Something went wrong", 'negative');
            } finally {
                this.isAdding = false;
            }
        },
        async search() {
            const requestID = ++this.searchRequestID;
            this.isSearching = true;
            try {
                const response = await this.postJSON("/api/search-references", {
                    "query": this.searchQuery || "",
                    "field": this.searchField,
                    "order": this.searchOrder
                });
                if (requestID !== this.searchRequestID) return; // a newer search is running
                if (response.ok) {
                    this.references = await response.json();
                } else {
                    this.references = [];
                    this.notify(await response.text(), 'negative');
                }
            } catch (error) {
                console.error(error);
            } finally {
                if (requestID === this.searchRequestID) {
                    this.isSearching = false;
                }
            }
        },
        keywordsList(reference) {
            if (!reference.keywords || reference.keywords === 'NA') return [];
            return reference.keywords.split(',').map(k => k.trim()).filter(Boolean);
        },
        citeCommand(reference) {
            return '\\cite{' + reference.refname + '}';
        },
        async copyText(text, message) {
            try {
                if (typeof Quasar !== 'undefined' && Quasar.copyToClipboard) {
                    await Quasar.copyToClipboard(text);
                } else {
                    await navigator.clipboard.writeText(text);
                }
                this.notify(message, 'green');
            } catch (error) {
                console.error(error);
                this.notify("Failed to copy", 'negative');
            }
        },
        viewSections(reference) {
            this.$emit('get-view', [reference.projectName, ...reference.sections.map(String)]);
            this.close();
        },
        openEdit(reference) {
            const hasProject = Boolean(reference.projectID && reference.projectName);
            this.editRef = {
                id: reference.id,
                refname: reference.refname,
                keywords: reference.keywords === 'NA' ? '' : reference.keywords,
                projectID: hasProject ? reference.projectID : null,
                sections: hasProject ? reference.sections.join(', ') : ''
            };
            this.showEditDialog = true;
        },
        async saveEdit() {
            if (!this.editRef || this.isSavingEdit) return;
            this.isSavingEdit = true;
            try {
                const response = await this.postJSON("/api/update-reference", {
                    "id": this.editRef.id,
                    "keywords": this.editRef.keywords,
                    "projectID": this.editRef.projectID,
                    "sections": this.editRef.projectID ? this.editRef.sections : ""
                });
                if (response.ok) {
                    const updated = await response.json();
                    const idx = this.references.findIndex(r => r.id === updated.id);
                    if (idx !== -1) {
                        this.references.splice(idx, 1, updated);
                    }
                    this.showEditDialog = false;
                    this.notify("Reference updated", 'green');
                } else {
                    this.notify(await response.text(), 'negative');
                }
            } catch (error) {
                console.error(error);
                this.notify("Something went wrong", 'negative');
            } finally {
                this.isSavingEdit = false;
            }
        },
        confirmDelete(reference) {
            this.$q.dialog({
                title: 'Delete reference?',
                message: `Delete [${reference.id}] ${reference.refname}? The associated sections will not be deleted.`,
                cancel: true,
                persistent: true
            }).onOk(() => {
                this.deleteReference(reference);
            });
        },
        async deleteReference(reference) {
            try {
                const response = await this.postJSON("/api/delete-reference", { "id": reference.id });
                if (response.ok) {
                    this.references = this.references.filter(r => r.id !== reference.id);
                    this.notify("Reference deleted", 'green');
                } else {
                    this.notify(await response.text(), 'negative');
                }
            } catch (error) {
                console.error(error);
                this.notify("Something went wrong", 'negative');
            }
        }
    },
    template: `
<q-dialog
    :model-value="modelValue"
    @update:model-value="$emit('update:modelValue', $event)"
>
    <q-card class="app-bg-color-5 app-main-text-color column no-wrap" style="width: 1100px; max-width: 95vw; height: 85vh;">

        <q-card-section class="row items-center q-pb-none">
            <q-icon name="menu_book" size="sm" class="q-mr-sm" />
            <div class="text-h6">Citations manager</div>
            <q-space />
            <q-btn icon="close" flat round dense @click="close" />
        </q-card-section>

        <!-- ADD REFERENCE START -->
        <q-card-section class="q-pb-none">
            <q-expansion-item dense icon="add" label="Add reference from DOI">
                <q-form @submit.prevent="addReference" class="q-pt-sm">
                    <div class="row q-col-gutter-sm">
                        <div class="col-12 col-md-6">
                            <q-input
                                v-model="newDOI"
                                dense filled
                                :dark="$q.dark.isActive"
                                label="DOI"
                                hint="e.g. 10.1038/nature12373 or https://doi.org/10.1038/nature12373"
                            />
                        </div>
                        <div class="col-12 col-md-6">
                            <q-input
                                v-model="newKeywords"
                                dense filled
                                :dark="$q.dark.isActive"
                                label="Keywords (optional)"
                                hint="Comma separated"
                            />
                        </div>
                        <div class="col-12 col-md-6">
                            <q-select
                                v-model="newProjectID"
                                :options="projectOptions"
                                emit-value map-options clearable
                                dense filled
                                :dark="$q.dark.isActive"
                                label="Project (optional)"
                            />
                        </div>
                        <div class="col-12 col-md-6">
                            <q-input
                                v-model="newSections"
                                :disable="!newProjectID"
                                dense filled
                                :dark="$q.dark.isActive"
                                label="Section IDs (optional)"
                                hint="Comma separated, e.g. 3, 12, 15"
                            />
                        </div>
                    </div>
                    <q-btn
                        type="submit"
                        color="primary"
                        icon="cloud_download"
                        label="Fetch BibTeX and add"
                        :loading="isAdding"
                        :disable="!newDOI.trim()"
                        class="full-width q-mt-md"
                    />
                </q-form>
            </q-expansion-item>
        </q-card-section>
        <!-- ADD REFERENCE END -->

        <!-- SEARCH BAR START -->
        <q-card-section class="row items-center q-col-gutter-sm">
            <div class="col-12 col-md">
                <q-input
                    v-model="searchQuery"
                    dense filled clearable
                    debounce="300"
                    :dark="$q.dark.isActive"
                    placeholder="Search references"
                >
                    <template v-slot:prepend>
                        <q-icon name="search" />
                    </template>
                </q-input>
            </div>
            <div class="col-auto">
                <q-btn-toggle v-model="searchField" :options="fieldOptions" no-caps dense unelevated toggle-color="primary" />
            </div>
            <div class="col-auto">
                <q-btn-toggle v-model="searchOrder" :options="orderOptions" no-caps dense unelevated toggle-color="primary" />
            </div>
        </q-card-section>
        <!-- SEARCH BAR END -->

        <q-separator />

        <!-- RESULTS START -->
        <q-card-section class="col scroll q-pt-sm">
            <div v-if="isSearching && references.length === 0" class="app-spinner-container q-mt-xl">
                <q-spinner color="primary" size="2em" />
            </div>

            <div v-else-if="references.length === 0" class="text-center q-mt-xl app-text-color-muted">
                No references found.
            </div>

            <q-list v-else separator>
                <q-item v-for="reference in references" :key="reference.id" class="q-py-md">
                    <q-item-section>
                        <q-item-label>
                            <q-badge color="primary" class="q-mr-sm">[{{ reference.id }}]</q-badge>
                            <span class="text-weight-medium">{{ reference.title }}</span>
                        </q-item-label>
                        <q-item-label caption class="app-text-color-muted q-mt-xs">
                            {{ reference.authors || 'NA' }} &middot; {{ reference.year || 'NA' }}
                        </q-item-label>
                        <q-item-label caption class="q-mt-xs">
                            <span class="app-ref-cite-code">{{ citeCommand(reference) }}</span>
                            <span class="q-ml-sm app-text-color-muted">doi: {{ reference.doi }}</span>
                        </q-item-label>
                        <q-item-label v-if="keywordsList(reference).length" class="q-mt-xs">
                            <q-chip
                                v-for="keyword in keywordsList(reference)"
                                :key="keyword"
                                dense size="sm"
                                color="primary" text-color="white"
                            >{{ keyword }}</q-chip>
                        </q-item-label>
                        <q-item-label v-if="reference.projectID" caption class="q-mt-xs app-text-color-muted">
                            project: {{ reference.projectName || 'project not found' }}
                            <span v-if="reference.sections.length"> &middot; sections: {{ reference.sections.join(', ') }}</span>
                        </q-item-label>
                    </q-item-section>

                    <q-item-section side top>
                        <div class="row no-wrap q-gutter-xs">
                            <q-btn round dense flat size="sm" icon="open_in_new" type="a" :href="reference.url" target="_blank">
                                <q-tooltip>Open DOI</q-tooltip>
                            </q-btn>
                            <q-btn
                                v-if="reference.projectName && reference.sections.length"
                                round dense flat size="sm" icon="visibility"
                                @click="viewSections(reference)"
                            >
                                <q-tooltip>View associated sections</q-tooltip>
                            </q-btn>
                            <q-btn round dense flat size="sm" icon="content_copy" @click="copyText(reference.bibtex, 'BibTeX copied')">
                                <q-tooltip>Copy BibTeX</q-tooltip>
                            </q-btn>
                            <q-btn round dense flat size="sm" icon="format_quote" @click="copyText(citeCommand(reference), 'Cite markup copied')">
                                <q-tooltip>Copy cite markup</q-tooltip>
                            </q-btn>
                            <q-btn round dense flat size="sm" icon="edit" @click="openEdit(reference)">
                                <q-tooltip>Edit</q-tooltip>
                            </q-btn>
                            <q-btn round dense flat size="sm" icon="delete" color="negative" @click="confirmDelete(reference)">
                                <q-tooltip>Delete</q-tooltip>
                            </q-btn>
                        </div>
                    </q-item-section>
                </q-item>
            </q-list>
        </q-card-section>
        <!-- RESULTS END -->

        <!-- EDIT REFERENCE DIALOG START -->
        <q-dialog v-model="showEditDialog">
            <q-card v-if="editRef" class="app-bg-color-5 app-main-text-color" style="width: 600px; max-width: 90vw;">
                <q-card-section>
                    <div class="text-h6">Edit reference</div>
                    <div class="text-caption app-text-color-muted">[{{ editRef.id }}] {{ editRef.refname }}</div>
                </q-card-section>
                <q-card-section class="q-gutter-md">
                    <q-input
                        v-model="editRef.keywords"
                        dense filled
                        :dark="$q.dark.isActive"
                        label="Keywords"
                        hint="Comma separated"
                    />
                    <q-select
                        v-model="editRef.projectID"
                        :options="projectOptions"
                        emit-value map-options clearable
                        dense filled
                        :dark="$q.dark.isActive"
                        label="Project"
                    />
                    <q-input
                        v-model="editRef.sections"
                        :disable="!editRef.projectID"
                        dense filled
                        :dark="$q.dark.isActive"
                        label="Section IDs"
                        hint="Comma separated, e.g. 3, 12, 15"
                    />
                </q-card-section>
                <q-card-actions align="right">
                    <q-btn flat color="primary" label="Cancel" v-close-popup />
                    <q-btn flat color="primary" label="Save" :loading="isSavingEdit" @click="saveEdit" />
                </q-card-actions>
            </q-card>
        </q-dialog>
        <!-- EDIT REFERENCE DIALOG END -->

    </q-card>
</q-dialog>
    `
});

export default CitationsManager;

