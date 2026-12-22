/** Prentiq Operations Overview — thin OWL shell around one batched RPC.
 *  Labels and figures come translated and formatted from the server; only
 *  the texts needed when the server does not answer live here. */
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import {
    Component,
    onMounted,
    onWillUnmount,
    useExternalListener,
    useState,
} from "@odoo/owl";

const { DateTime } = luxon;

// A screen on the wall keeps itself up to date; one in a hidden tab waits
// until somebody returns to it.
const STALE_AFTER = 2 * 60 * 1000;
const CHECK_EVERY = 30 * 1000;

export class PrentiqOverview extends Component {
    static template = "printing_production.PrentiqOverview";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = useState({ data: null, loading: false, error: "", updatedAt: null });
        this.lastLoad = 0;
        this.pending = false;
        useExternalListener(document, "visibilitychange", () => this.refreshIfStale());
        let timer;
        onMounted(() => {
            timer = browser.setInterval(() => this.refreshIfStale(), CHECK_EVERY);
        });
        onWillUnmount(() => browser.clearInterval(timer));
        // Not awaited: the page shows a loading state at once instead of
        // keeping the previous screen until the figures are ready.
        this.load();
    }

    /** @param {boolean} silent a refresh nobody asked for: the page and the
     *  keyboard focus stay as they are until the new figures arrive */
    async load(silent = false) {
        if (!silent) {
            this.state.loading = true;
        }
        if (this.pending) {
            return;
        }
        this.pending = true;
        // Counted from the start of the attempt, so that a server that does
        // not answer is asked again at the same calm pace.
        this.lastLoad = Date.now();
        try {
            this.state.data = await (silent ? this.orm.silent : this.orm).call(
                "mrp.production",
                "get_prentiq_overview_data",
                []
            );
            this.state.updatedAt = DateTime.now();
            this.state.error = "";
        } catch (error) {
            // Keep the last figures on screen, but say that they are old.
            this.state.error =
                error?.exceptionName === "odoo.exceptions.AccessError"
                    ? error.data?.message || _t("You do not have access to this page.")
                    : _t("The figures could not be loaded. Check the connection and try again.");
        } finally {
            this.pending = false;
            this.state.loading = false;
        }
    }

    refreshIfStale() {
        if (
            document.visibilityState === "visible" &&
            Date.now() - this.lastLoad >= STALE_AFTER
        ) {
            this.load(true);
        }
    }

    get updatedLabel() {
        return this.state.updatedAt
            ? this.state.updatedAt.toLocaleString(DateTime.TIME_SIMPLE)
            : "";
    }

    tiles(keys) {
        const { kpis, money_kpis } = this.state.data;
        const byKey = Object.fromEntries([...kpis, ...money_kpis].map((kpi) => [kpi.key, kpi]));
        return keys.map((key) => byKey[key]).filter(Boolean);
    }

    open(actionSpec) {
        if (!actionSpec) {
            return;
        }
        if (actionSpec.xmlid) {
            this.actionService.doAction(actionSpec.xmlid);
            return;
        }
        const action = {
            type: "ir.actions.act_window",
            res_model: actionSpec.res_model,
        };
        if (actionSpec.res_id) {
            // Server-provided views keep jobs on the business-first Print
            // Job form instead of the raw manufacturing form.
            action.res_id = actionSpec.res_id;
            action.views = actionSpec.views || [[false, "form"]];
        } else {
            action.name = actionSpec.name;
            action.domain = actionSpec.domain || [];
            action.views = actionSpec.views || [[false, "list"], [false, "form"]];
            action.mobile_view_mode = "kanban";
            if (actionSpec.search_view_id) {
                action.search_view_id = actionSpec.search_view_id;
            }
        }
        this.actionService.doAction(action);
    }
}

registry.category("actions").add("prentiq_overview", PrentiqOverview);
