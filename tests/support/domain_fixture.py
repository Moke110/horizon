from hostrun.domain_operations import ArchiveOperations, KnowledgeOperations, MaintenanceOperations


class DomainFixture(KnowledgeOperations, ArchiveOperations, MaintenanceOperations):
    entities = KnowledgeOperations.entities + ArchiveOperations.entities + MaintenanceOperations.entities
