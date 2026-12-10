/* API of the judges theme (server: api/judges/): the club's competition judges, Adhérents › Juges.
   Conventions of every service: frontend/AGENTS.md § API services. */
import { unwrap, type ApiClient } from "../lib/client";

/** Return type inferred on purpose: each method answers the body type of its route in the contract. */
export function createJudgesApi(client: ApiClient) {
  return {
    /** The judges, and the members of the season with a judge diploma who are not in the list. */
    list: () => unwrap(client.GET("/api/judges")),
    addMember: (userId: number) => unwrap(client.POST("/api/judges", { body: { type: "MEMBER", user_id: userId } })),
    remove: (judgeId: number) => unwrap(client.DELETE("/api/judges/{judge_id}", { params: { path: { judge_id: judgeId } } })),
  };
}
