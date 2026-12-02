declare module "prismjs" {
  const Prism: {
    languages: Record<string, any>;
    highlight: (text: string, grammar: any, language: string) => string;
  };
  export default Prism;
}
declare module "prismjs/components/*";
