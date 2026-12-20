/* API of the judges theme (server: api/judges/): the club's competition judges, Adhérents › Juges.
   Conventions of every service: frontend/AGENTS.md § API services. */
import { unwrap, type ApiClient, type Schemas } from "../lib/client";

/** Return type inferred on purpose: each method answers the body type of its route in the contract. */
export function createJudgesApi(client: ApiClient) {
  return {
    list: () => unwrap(client.GET("/api/judges")),
    addMember: (userId: number) => unwrap(client.POST("/api/judges", { body: { type: "MEMBER", user_id: userId } })),
    /** The parent of a member (childId, who gives the address), without a record of their own, and their other children. */
    addParent: (childId: number, fields: Schemas["ParentFields"], otherChildIds: number[]) =>
      unwrap(client.POST("/api/judges", { body: { type: "PARENT", user_id: childId, ...fields, other_child_ids: otherChildIds } })),
    /** The possible children of every judge, neither linked nor dismissed (admin). */
    childSuggestions: () => unwrap(client.GET("/api/judges/child-suggestions")),
    /** The possible children of a parent being added (admin). */
    suggestChildren: (parent: Schemas["ParentIdentityIn"]) => unwrap(client.POST("/api/judges/child-suggestions", { body: parent })),
    /** Replaces every detail of a parent judge (a member: only their diplomas, setDiplomas). */
    editParent: (judgeId: number, fields: Schemas["ParentFields"]) =>
      unwrap(client.PATCH("/api/judges/{judge_id}", { params: { path: { judge_id: judgeId } }, body: fields })),
    /** Replaces the judge diplomas of a member, until the next FFME import. */
    setDiplomas: (judgeId: number, qualifications: Schemas["QualificationIn"][]) =>
      unwrap(client.PUT("/api/judges/{judge_id}/diplomas", { params: { path: { judge_id: judgeId } }, body: { qualifications } })),
    /** linked, or dismissed: not their child, or not linked any more. */
    setChild: (judgeId: number, childId: number, status: Schemas["ChildStatusIn"]["status"]) =>
      unwrap(
        client.PUT("/api/judges/{judge_id}/children/{user_id}", {
          params: { path: { judge_id: judgeId, user_id: childId } },
          body: { status },
        }),
      ),
    /** The linked child who gives a parent judge their address. */
    setReferenceChild: (judgeId: number, childId: number) =>
      unwrap(client.PUT("/api/judges/{judge_id}/reference-child", { params: { path: { judge_id: judgeId } }, body: { user_id: childId } })),
    remove: (judgeId: number) => unwrap(client.DELETE("/api/judges/{judge_id}", { params: { path: { judge_id: judgeId } } })),
  };
}
