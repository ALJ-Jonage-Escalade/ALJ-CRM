/* People suggested as a parent judge: the child's emergency contacts and HelloAsso payer. */
import { describe, expect, it } from "vitest";
import { suggestedParents } from "./parentJudge";

const registration = (payer: string, payer_email: string, ...contacts: [name: string, phone: string][]) => ({
  last_name: "DIGGORY",
  first_name: "Cedric",
  payer,
  payer_email,
  emergency_contacts: contacts.map(([name, phone]) => ({ name, phone })),
});

describe("suggestedParents", () => {
  it("completes the contact who is also the payer with their e-mail address", () => {
    const child = registration("Amos Diggory", "amos@test.com", ["DIGGORY Amos", "06 11 11 11 11"], ["Molly WEASLEY", "06 22 22 22 22"]);
    expect(suggestedParents([child])).toEqual([
      { last_name: "DIGGORY", first_name: "Amos", phone: "06 11 11 11 11", email: "amos@test.com" },
      { last_name: "WEASLEY", first_name: "Molly", phone: "06 22 22 22 22", email: "" },
    ]);
  });

  it("adds a payer who is not a contact, never the member themselves nor a contact without a name", () => {
    const paidByMother = registration("Anne Marie DIGGORY", "anne@test.com", ["", "06 11 11 11 11"]);
    const paidByThemselves = registration("Cédric Diggory", "cedric@test.com");
    expect(suggestedParents([paidByMother, paidByThemselves])).toEqual([
      { last_name: "DIGGORY", first_name: "Anne Marie", phone: "", email: "anne@test.com" },
    ]);
  });
});
