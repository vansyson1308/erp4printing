/** Prentiq Operations Overview — thin OWL shell around one batched RPC.
 *  All labels/figures come translated and computed from the server. */
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class PrentiqOverview extends Component {
    static template = "printing_production.PrentiqOverview";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = useState({ data: null });
        onWillStart(async () => {
            this.state.data = await this.orm.call(
                "mrp.production", "get_prentiq_overview_data", []);
        });
    }

    open(actionSpec) {
        if (!actionSpec) {
            return;
        }
        if (actionSpec.res_id) {
            // Server-provided views keep jobs on the business-first Print
            // Job form instead of the raw manufacturing form.
            this.actionService.doAction({
                type: "ir.actions.act_window",
                res_model: actionSpec.res_model,
                res_id: actionSpec.res_id,
                views: actionSpec.views || [[false, "form"]],
            });
            return;
        }
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: actionSpec.name,
            res_model: actionSpec.res_model,
            domain: actionSpec.domain || [],
            views: actionSpec.views || [[false, "list"], [false, "form"]],
        });
    }

    openJob(jobId) {
        const formViewId = this.state.data?.job_form_view_id || false;
        this.open({
            res_model: "mrp.production",
            res_id: jobId,
            views: [[formViewId, "form"]],
        });
    }
}

registry.category("actions").add("prentiq_overview", PrentiqOverview);
