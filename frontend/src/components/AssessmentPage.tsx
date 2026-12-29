import type { Api } from "../api";
import { href } from "../router";
import { useLoad } from "../useLoad";
import ApplicantRights from "./ApplicantRights";
import Assistant from "./Assistant";
import AssessmentView from "./AssessmentView";
import LoanOffer from "./LoanOffer";

interface Props { api: Api; id: string; canDecide: boolean; canDisburse: boolean }

export default function AssessmentPage({ api, id, canDecide, canDisburse }: Props) {
  const { data: record, error, reload } = useLoad(() => api.read(id), `assessment:${id}`);
  const { data: assistant } = useLoad(api.assistant, "assistant");

  return (
    <>
      <p className="crumb">
        <a href={href({ page: "queue" })}>← Work queue</a>
        {record && <> · <a href={href({ page: "customer", id: String(record.application_id) })}>Customer page</a></>}
      </p>
      {error && <p role="alert" className="error">{error}</p>}
      {!record ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <AssessmentView record={record} onDecide={canDecide ? async (choice, reason) => {
            await api.decide(id, choice, reason);
            await reload();
          } : undefined} />
          {!record.consent_withdrawn && (
            <Assistant key={id} mode={assistant?.mode ?? "off"} title="Ask about this assessment" ask={(question) => api.ask(id, question)}
              examples={["Why does this need review?", "What raised the risk estimate?"]} />
          )}
          <LoanOffer api={api} record={record} canOffer={canDecide} canDisburse={canDisburse} onChange={reload} />
          <ApplicantRights api={api} record={record} canAct={canDecide} onChange={reload} />
        </>
      )}
    </>
  );
}
