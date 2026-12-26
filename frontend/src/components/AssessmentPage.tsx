import type { Api } from "../api";
import { href } from "../router";
import { useLoad } from "../useLoad";
import ApplicantRights from "./ApplicantRights";
import AssessmentView from "./AssessmentView";
import LoanOffer from "./LoanOffer";

interface Props { api: Api; id: string; canDecide: boolean; canDisburse: boolean }

export default function AssessmentPage({ api, id, canDecide, canDisburse }: Props) {
  const { data: record, error, reload } = useLoad(() => api.read(id), id);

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
          <LoanOffer api={api} record={record} canOffer={canDecide} canDisburse={canDisburse} onChange={reload} />
          <ApplicantRights api={api} record={record} canAct={canDecide} onChange={reload} />
        </>
      )}
    </>
  );
}
