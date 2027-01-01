const { defineComponent } = Vue;

import DirectoryPicker from '/static/js/vue_assets/components/directory_picker.js';

const NODE_ICONS = {
    notebook: 'menu_book',
    chapter: 'bookmark',
    section: 'article',
    directory: 'folder',
    file: 'insert_drive_file'
};

const ExportProject = defineComponent({
    name: 'ExportProject',
    components: {
        DirectoryPicker
    },
    props: {
        modelValue: { type: Boolean, default: false },
        projectId: { type: [String, Number], default: "" },
        projectName: { type: String, default: "" }
    },
    emits: ['update:modelValue'],
    data () {
        return {
            panels: this.createPanels({}),
            filter: "",
            includeSectionFiles: true,
            isFetching: false,
            isExporting: false,
            showDirectoryPicker: false
        }
    },
    computed: {
        selection() {
            return this.panels.flatMap(panel => panel.ticked);
        },
        summary() {
            // A section can belong to more than one chapter, but it is exported once.
            const sections = new Set(
                this.selection.filter(key => key.startsWith("section:")).map(key => key.split(":")[2])
            );
            const paths = this.selection.filter(key => key.startsWith("path:")).length;
            return sections.size + " section(s) and " + paths + " file(s) or empty folder(s) selected";
        }
    },
    watch: {
        modelValue(isOpen) {
            if (isOpen) {
                this.filter = "";
                this.fetchTree();
            }
        },
        filter(value) {
            if (value) {
                this.$nextTick(() => this.setExpanded(true));
            }
        }
    },
    methods: {
        createPanels(data) {
            return [
                {
                    id: 'notebooks',
                    title: 'Notebooks',
                    icon: 'menu_book',
                    emptyLabel: 'No notebooks available.',
                    nodes: data['notebooks'] || [],
                    ticked: []
                },
                {
                    id: 'files',
                    title: 'Files and folders',
                    icon: 'folder',
                    emptyLabel: 'No other files in the project directory.',
                    nodes: data['files'] || [],
                    ticked: []
                }
            ];
        },
        nodeIcon(node) {
            return NODE_ICONS[node.type];
        },
        notifyError(message) {
            this.$q.notify({
                message: message,
                color: 'negative',
                position: "top-right"
            })
        },
        setExpanded(expanded) {
            (this.$refs.trees || []).forEach(tree => expanded ? tree.expandAll() : tree.collapseAll());
        },
        selectAll(panel) {
            const keys = [];
            const visit = (node) => {
                if (node.disabled) {
                    return;
                }
                if (node.children && node.children.length) {
                    node.children.forEach(visit);
                } else {
                    keys.push(node.key);
                }
            };
            panel.nodes.forEach(visit);
            panel.ticked = keys;
        },
        async fetchTree() {
            this.isFetching = true;
            this.panels = this.createPanels({});
            try {
                const response = await fetch("/api/get-project-export-tree", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({"projectID": this.projectId})
                });
                if (response.ok) {
                    this.panels = this.createPanels(await response.json());
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Something went wrong");
            } finally {
                this.isFetching = false;
            }
        },
        async exportProject(destination) {
            this.isExporting = true;
            try {
                const response = await fetch("/api/export-project", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        "projectID": this.projectId,
                        "destination": destination,
                        "selection": this.selection,
                        "includeSectionFiles": this.includeSectionFiles
                    })
                });
                if (response.ok) {
                    const data = await response.json();
                    this.showDirectoryPicker = false;
                    this.$emit('update:modelValue', false);
                    this.$q.notify({
                        message: "Project exported to " + data['path'],
                        color: 'green',
                        position: "top-right"
                    })
                    if (data['missing_references'].length) {
                        this.$q.notify({
                            message: "Cited references not found: " + data['missing_references'].join(", "),
                            color: 'warning',
                            position: "top-right"
                        })
                    }
                } else {
                    this.notifyError(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notifyError("Something went wrong");
            } finally {
                this.isExporting = false;
            }
        }
    },
    template: `
    <q-dialog
        :model-value="modelValue"
        @update:model-value="$emit('update:modelValue', $event)"
        persistent
    >
        <q-card class="app-bg-color-5" style="width: 1200px; max-width: 90vw;">
            <q-card-section class="row items-center bg-primary text-white q-py-md">
                <q-icon name="drive_folder_upload" size="28px" class="q-mr-sm" />
                <div class="text-h6">Export project: {{ projectName }}</div>
                <q-space />
                <q-btn icon="close" flat round dense v-close-popup />
            </q-card-section>

            <q-card-section class="row items-center no-wrap q-gutter-sm q-pb-none">
                <q-input
                    class="col"
                    v-model="filter"
                    dense
                    outlined
                    clearable
                    debounce="300"
                    placeholder="Filter by name"
                >
                    <template v-slot:prepend>
                        <q-icon name="search" />
                    </template>
                </q-input>
                <q-btn flat round color="primary" icon="unfold_more" aria-label="Expand all" @click="setExpanded(true)">
                    <q-tooltip>Expand all</q-tooltip>
                </q-btn>
                <q-btn flat round color="primary" icon="unfold_less" aria-label="Collapse all" @click="setExpanded(false)">
                    <q-tooltip>Collapse all</q-tooltip>
                </q-btn>
            </q-card-section>

            <q-card-section class="relative-position">
                <div class="row q-col-gutter-md">
                    <div v-for="panel in panels" :key="panel.id" class="col-12 col-md-6">
                        <div class="vendor-group">
                            <div class="row items-center q-px-md q-py-sm">
                                <q-icon :name="panel.icon" color="primary" size="20px" class="q-mr-sm" />
                                <div class="text-weight-medium">{{ panel.title }}</div>
                                <q-space />
                                <q-btn
                                    flat dense no-caps
                                    size="sm"
                                    class="q-px-sm app-main-text-color"
                                    label="Select all"
                                    :disable="!panel.nodes.length"
                                    @click="selectAll(panel)"
                                />
                                <q-btn
                                    flat dense no-caps
                                    size="sm"
                                    class="q-px-sm app-main-text-color"
                                    label="Clear"
                                    :disable="!panel.ticked.length"
                                    @click="panel.ticked = []"
                                />
                            </div>
                            <q-separator />
                            <q-scroll-area style="height: 48vh;">
                                <q-tree
                                    ref="trees"
                                    class="q-pa-sm"
                                    :nodes="panel.nodes"
                                    node-key="key"
                                    label-key="label"
                                    tick-strategy="leaf-filtered"
                                    v-model:ticked="panel.ticked"
                                    :filter="filter || ''"
                                    :no-nodes-label="isFetching ? ' ' : panel.emptyLabel"
                                    no-results-label="Nothing matches the filter."
                                    no-transition
                                >
                                    <template v-slot:default-header="prop">
                                        <div class="row items-center no-wrap">
                                            <q-icon :name="nodeIcon(prop.node)" color="primary" size="18px" class="q-mr-sm" />
                                            <span :class="{'text-weight-medium': prop.node.type === 'notebook'}">{{ prop.node.label }}</span>
                                            <q-badge
                                                v-if="prop.node.children && prop.node.children.length"
                                                rounded
                                                color="primary"
                                                class="q-ml-sm"
                                            >{{ prop.node.children.length }}</q-badge>
                                            <span
                                                v-if="prop.node.type === 'section'"
                                                class="q-ml-sm text-caption app-text-color-muted"
                                            >[{{ prop.node.refID }}]</span>
                                        </div>
                                    </template>
                                </q-tree>
                            </q-scroll-area>
                        </div>
                    </div>
                </div>
                <q-inner-loading :showing="isFetching" color="primary" />
            </q-card-section>

            <q-card-section class="q-pt-none">
                <q-checkbox
                    v-model="includeSectionFiles"
                    dense
                    color="primary"
                    label="Include the files of the selected sections (figures, data, documents)"
                />
            </q-card-section>

            <q-separator />

            <q-card-actions class="q-pa-md">
                <div class="text-caption app-main-text-color">{{ summary }}</div>
                <q-space />
                <q-btn flat no-caps label="Cancel" class="app-main-text-color" v-close-popup />
                <q-btn
                    color="primary"
                    no-caps
                    icon="drive_folder_upload"
                    label="Export"
                    :disable="!selection.length || isFetching"
                    @click="showDirectoryPicker = true"
                />
            </q-card-actions>
        </q-card>
    </q-dialog>

    <directory-picker
        v-model="showDirectoryPicker"
        title="Select where to export the project"
        confirm-label="Export here"
        :loading="isExporting"
        @select="exportProject"
    />
    `
});

export default ExportProject;
