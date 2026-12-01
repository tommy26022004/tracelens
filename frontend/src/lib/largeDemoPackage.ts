import { validatePackage } from './packageValidation';

const documents = import.meta.glob('./fixtures/large-package/**/*.pdf', {
    eager: true,
    query: '?url',
    import: 'default'
}) as Record<string, string>;

export async function createLargeDemoPackage(): Promise<File[]> {
    const entries = Object.entries(documents).sort(([first], [second]) => first.localeCompare(second));
    if (entries.length !== 32) throw new Error('The 32-document sample package is incomplete. Please try again later.');

    const files = await Promise.all(entries.map(async ([path, url]) => {
        const response = await fetch(url);
        if (!response.ok) throw new Error('A sample document could not be loaded. Please retry.');
        const relativePath = path.split('/large-package/')[1];
        const name = relativePath.replaceAll('/', '_');
        return new File([await response.blob()], name, { type: 'application/pdf', lastModified: 0 });
    }));
    const packageError = validatePackage(files);
    if (packageError) throw new Error(packageError);
    return files;
}
