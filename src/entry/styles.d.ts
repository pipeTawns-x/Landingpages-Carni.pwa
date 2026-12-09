/**
 * `?shell` is not read by any plugin: the shell entry adds it to the stylesheets it shares with
 * the other entries so its copy stays out of their shared chunk (see src/entry/shell.ts).
 * TypeScript only needs to know that such an import is a side-effect import of a stylesheet.
 */
declare module '*.css?shell';
