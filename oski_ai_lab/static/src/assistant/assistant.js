import { Component, proxy, signal } from "@odoo/owl";

import { Dropdown } from "@web/core/dropdown/dropdown";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class Assistant extends Component {
    static components = { Dropdown };
    static template = "oski_ai_lab.Assistant";

    inputRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.dropdown = useDropdownState();
        // La conversation vit dans le composant : elle disparaît au rechargement de la page.
        this.state = proxy({ turns: [], question: "", busy: false });
    }

    /** Ce que le serveur reçoit comme historique : le texte des tours, rien d'autre. */
    get history() {
        return this.state.turns
            .filter((turn) => turn.content)
            .map((turn) => ({ role: turn.role, content: turn.content }));
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.send();
        }
    }

    async send() {
        const question = this.state.question.trim();
        if (!question || this.state.busy) {
            return;
        }
        const history = this.history;
        this.state.turns.push({ role: "user", content: question });
        this.state.question = "";
        this.state.busy = true;
        try {
            const result = await this.orm.call("ailab.agent", "ask", [question, history]);
            this.state.turns.push({
                role: "assistant",
                content: result.answer,
                steps: result.steps,
                proposals: result.proposals.map((proposal) => ({ ...proposal, status: "pending" })),
            });
        } finally {
            this.state.busy = false;
            this.inputRef()?.focus();
        }
    }

    async confirm(proposal) {
        await this.orm.call("ailab.agent", "apply", [proposal.model, proposal.id, proposal.values]);
        proposal.status = "done";
    }

    refuse(proposal) {
        proposal.status = "refused";
    }

    clear() {
        this.state.turns = [];
    }
}

registry.category("systray").add("oski_ai_lab.assistant", { Component: Assistant }, { sequence: 30 });
