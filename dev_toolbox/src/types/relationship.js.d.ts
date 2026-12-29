declare module "relationship.js" {
  interface RelationshipOptions {
    text: string;
    sex?: number;
    reverse?: boolean;
    type?: "default" | "chain";
    mode?: string;
    optimal?: boolean;
  }

  function relationship(options: RelationshipOptions): string[];
  export default relationship;
}
