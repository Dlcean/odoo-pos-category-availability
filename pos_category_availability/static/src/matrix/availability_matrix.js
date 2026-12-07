/** @odoo-module **/
/**
 * Matrice « catégories POS x points de vente ».
 *
 * Chaque clic est enregistré immédiatement côté serveur
 * (pos.config.set_category_availability), qui applique les règles
 * parents/enfants et renvoie la matrice à jour : l'écran affiche donc
 * toujours l'état réel de la base.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

export class PosCategoryAvailabilityMatrix extends Component {
    static template = "pos_category_availability.Matrix";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({
            loading: true,
            busy: false,
            search: "",
            configs: [],
            categories: [],
            available: {},
        });
        onWillStart(() => this.load());
    }

    // ------------------------------------------------------------------
    // Données
    // ------------------------------------------------------------------
    async load() {
        this.applyMatrix(
            await this.orm.call("pos.config", "get_category_availability_matrix", [])
        );
    }

    applyMatrix(matrix) {
        this.state.configs = matrix.configs;
        this.state.categories = matrix.categories;
        // {config_id: Set(categ_id)} pour des tests rapides dans le template
        const available = {};
        for (const [configId, categIds] of Object.entries(matrix.available)) {
            available[configId] = new Set(categIds);
        }
        this.state.available = available;
        this.state.loading = false;
    }

    async rpc(method, args) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.applyMatrix(await this.orm.call("pos.config", method, args));
        } catch (error) {
            // Erreurs métier (UserError) : affichées par le gestionnaire
            // d'erreurs d'Odoo ; on recharge pour rester synchronisé.
            await this.load();
            throw error;
        } finally {
            this.state.busy = false;
        }
    }

    // ------------------------------------------------------------------
    // Affichage
    // ------------------------------------------------------------------
    get visibleCategories() {
        const term = this.state.search.trim().toLowerCase();
        if (!term) {
            return this.state.categories;
        }
        return this.state.categories.filter((c) => c.name.toLowerCase().includes(term));
    }

    isChecked(configId, categId) {
        return this.state.available[configId]?.has(categId) || false;
    }

    isRowFull(categId) {
        return this.state.configs.every((c) => this.isChecked(c.id, categId));
    }

    countFor(configId) {
        return this.state.available[configId]?.size || 0;
    }

    indentStyle(category) {
        return `padding-left: ${0.75 + category.depth * 1.5}rem;`;
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------
    toggleCell(configId, categId) {
        return this.rpc("set_category_availability", [
            [configId],
            [categId],
            !this.isChecked(configId, categId),
        ]);
    }

    toggleRow(categId) {
        return this.rpc("set_category_availability", [
            this.state.configs.map((c) => c.id),
            [categId],
            !this.isRowFull(categId),
        ]);
    }

    checkColumn(configId) {
        return this.rpc("set_category_availability", [
            [configId],
            this.state.categories.map((c) => c.id),
            true,
        ]);
    }

    resetColumn(configId) {
        return this.rpc("reset_category_availability", [[configId]]);
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
    }
}

registry
    .category("actions")
    .add("pos_category_availability_matrix", PosCategoryAvailabilityMatrix);
