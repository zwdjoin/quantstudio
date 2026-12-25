import type { DataManagementService, DataVersion } from './dataManagement';
export type QualityEvidence = { version: DataVersion; kind: 'version-metadata'; checkedAt: string };
export interface QCService {
  inspect(version: string, signal?: AbortSignal): Promise<QualityEvidence>;
}
// The backend exposes version quality metadata, with no standalone QC execution API.
export function createApiQCService(data: DataManagementService): QCService {
  return { async inspect(version, signal) {
    const found = (await data.versions(signal)).find(item => item.version === version);
    if (!found) throw Error('指定版本不在当前版本列表中');
    return { version: found, kind: 'version-metadata', checkedAt: new Date().toISOString() };
  } };
}
