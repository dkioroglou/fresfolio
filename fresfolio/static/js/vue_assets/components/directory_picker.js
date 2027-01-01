const { defineComponent } = Vue;

// Browses the directories of the machine that runs fresfolio.
const DirectoryPicker = defineComponent({
    name: 'DirectoryPicker',
    props: {
        modelValue: { type: Boolean, default: false },
        title: { type: String, default: "Select directory" },
        confirmLabel: { type: String, default: "Select" },
        requireProject: { type: Boolean, default: false },
        loading: { type: Boolean, default: false }
    },
    emits: ['update:modelValue', 'select'],
    data () {
        return {
            currentPath: "",
            pathInput: "",
            parentPath: null,
            isProject: false,
            directories: [],
            isFetching: false
        }
    },
    computed: {
        canConfirm() {
            return !!this.currentPath
                && !this.isFetching
                && (this.pathInput || "").trim() === this.currentPath
                && (!this.requireProject || this.isProject);
        }
    },
    watch: {
        modelValue(isOpen) {
            if (isOpen) {
                this.openDirectory(this.currentPath);
            }
        }
    },
    methods: {
        async openDirectory(path) {
            if (this.isFetching) {
                return;
            }
            this.isFetching = true;
            try {
                const response = await fetch("/api/list-directories", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({"path": path || ""})
                });
                if (response.ok) {
                    const data = await response.json();
                    this.currentPath = data['path'];
                    this.pathInput = data['path'];
                    this.parentPath = data['parent'];
                    this.isProject = data['is_project'];
                    this.directories = data['directories'];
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
        notifyError(message) {
            this.$q.notify({
                message: message,
                color: 'negative',
                position: "top-right"
            })
        }
    },
    template: `
    <q-dialog
        :model-value="modelValue"
        @update:model-value="$emit('update:modelValue', $event)"
        persistent
    >
        <q-card class="app-bg-color-5" style="width: 700px; max-width: 90vw;">
            <q-card-section class="row items-center bg-primary text-white q-py-sm">
                <q-icon name="folder_open" size="24px" class="q-mr-sm" />
                <div class="text-h6">{{ title }}</div>
                <q-space />
                <q-btn icon="close" flat round dense :disable="loading" v-close-popup />
            </q-card-section>

            <q-card-section>
                <div class="row items-center no-wrap q-gutter-sm">
                    <q-btn
                        flat round dense
                        color="primary"
                        icon="arrow_upward"
                        aria-label="Parent directory"
                        :disable="!parentPath || isFetching"
                        @click="openDirectory(parentPath)"
                    >
                        <q-tooltip>Parent directory</q-tooltip>
                    </q-btn>
                    <q-btn
                        flat round dense
                        color="primary"
                        icon="home"
                        aria-label="Home directory"
                        :disable="isFetching"
                        @click="openDirectory('')"
                    >
                        <q-tooltip>Home directory</q-tooltip>
                    </q-btn>
                    <q-input
                        class="col"
                        v-model="pathInput"
                        dense
                        outlined
                        label="Path (press Enter to open)"
                        @keydown.enter.prevent="openDirectory(pathInput)"
                    />
                </div>

                <q-scroll-area class="q-mt-md" style="height: 45vh;">
                    <q-list separator>
                        <q-item
                            v-for="directory in directories"
                            :key="directory.path"
                            clickable
                            :disable="isFetching"
                            @click="openDirectory(directory.path)"
                        >
                            <q-item-section avatar>
                                <q-icon :name="directory.is_project ? 'inventory_2' : 'folder'" color="primary" />
                            </q-item-section>
                            <q-item-section>{{ directory.name }}</q-item-section>
                            <q-item-section side v-if="directory.is_project">
                                <q-badge color="primary">project</q-badge>
                            </q-item-section>
                        </q-item>
                    </q-list>
                    <div v-if="!directories.length && !isFetching" class="q-pa-md app-text-color-muted">
                        No subdirectories.
                    </div>
                    <q-inner-loading :showing="isFetching" color="primary" />
                </q-scroll-area>

                <div v-if="requireProject" class="q-mt-sm text-caption app-main-text-color">
                    <template v-if="isProject">
                        <q-icon name="check_circle" color="positive" /> This directory contains a project.
                    </template>
                    <template v-else>
                        Open the directory of the project, the one that contains project.db.
                    </template>
                </div>
            </q-card-section>

            <q-card-actions align="right" class="q-px-md q-pb-md">
                <q-btn flat no-caps label="Cancel" class="app-main-text-color" :disable="loading" v-close-popup />
                <q-btn
                    color="primary"
                    no-caps
                    :label="confirmLabel"
                    :disable="!canConfirm"
                    :loading="loading"
                    @click="$emit('select', currentPath)"
                />
            </q-card-actions>
        </q-card>
    </q-dialog>
    `
});

export default DirectoryPicker;
