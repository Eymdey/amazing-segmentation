# 🔐 Documentation RGPD - Segmentation Client Amazing

## 1. SYNTHÈSE EXÉCUTIVE

### Projet
**Nom** : Segmentation Comportementale Client Amazing  
**Responsable** : Lead Data & MLOps Team  
**Date** : Décembre 2024  
**Version** : 1.2.0  

### Évaluation Impact
**Niveau de risque** : **MODÉRÉ** (Score: 6/10)  
**Base légale** : Intérêt légitime (Art. 6.1.f RGPD)  
**Validation DPO** : ✅ Conforme sous réserve des mesures techniques

## 2. CARTOGRAPHIE DES DONNÉES

### 2.1 Données Collectées

| Catégorie | Données | Sensibilité | Durée Conservation |
|-----------|---------|-------------|-------------------|
| **Identifiants** | user_id (pseudonymisé) | Moyenne | 24 mois |
| **Comportement** | Événements navigation | Faible | 24 mois |
| **Transactionnel** | Historique achats | Moyenne | 24 mois |
| **Produits** | Préférences catégories | Faible | 24 mois |
| **Temporel** | Timestamps activité | Faible | 24 mois |

### 2.2 Flux de Données

```mermaid
graph LR
    A[Events Raw] -->|Pseudonymisation| B[ETL Pipeline]
    B -->|Features| C[ML Models]
    C -->|Segments| D[Redshift DW]
    D -->|Insights| E[Marketing]
    
    B -.->|Purge 24m| F[Deletion]
    D -.->|Export| G[GDPR API]
```

### 2.3 Localisation

- **Stockage Principal** : AWS eu-west-1 (Irlande) 🇮🇪
- **Backup** : AWS eu-central-1 (Francfort) 🇩🇪
- **Transferts hors UE** : ❌ Aucun

## 3. MESURES DE PROTECTION

### 3.1 Mesures Techniques

#### Pseudonymisation
```python
def pseudonymize_user_id(user_id: str) -> str:
    """SHA-256 + salt unique par environnement"""
    salt = os.environ.get("HASH_SALT")  # Rotation trimestrielle
    return hashlib.sha256(f"{user_id}{salt}".encode()).hexdigest()
```

✅ **Implémenté** : Hash irréversible SHA-256  
✅ **Salt** : Unique par environnement, stocké en HSM  
✅ **Mapping** : Table de correspondance isolée (accès DPO only)

#### Chiffrement
- **Au repos** : AES-256-GCM (AWS KMS)
- **En transit** : TLS 1.3 minimum
- **Clés** : Rotation automatique 90 jours

#### Minimisation
- PII supprimées après feature engineering
- Agrégation au niveau comportemental uniquement
- Pas de données socio-démographiques

### 3.2 Mesures Organisationnelles

#### Accès et Habilitations
| Rôle | Accès | Justification |
|------|-------|---------------|
| Data Scientists | Features anonymisées | Modélisation |
| Data Engineers | Pipeline ETL | Maintenance |
| Marketing | Segments agrégés | Activation |
| DPO | Table mapping | Droits RGPD |
| SRE | Logs techniques | Monitoring |

#### Audit Trail
```json
{
  "timestamp": "2024-12-15T10:30:00Z",
  "user": "data-scientist-01",
  "action": "model_training",
  "data_accessed": "features_anonymized",
  "purpose": "quarterly_retraining",
  "retention": "90_days"
}
```

## 4. DROITS DES PERSONNES CONCERNÉES

### 4.1 Procédures Implémentées

#### Droit d'Accès (Art. 15)
```bash
# API endpoint
GET /gdpr/user/{user_id}/data
Authorization: Bearer {gdpr_token}

# Response
{
  "user_hash": "a3f5b...",
  "segment": "Premium Loyal",
  "features": {...},
  "last_updated": "2024-12-01",
  "retention_until": "2026-12-01"
}
```

#### Droit à l'Effacement (Art. 17)
```bash
# API endpoint  
DELETE /gdpr/user/{user_id}
Authorization: Bearer {gdpr_token}

# Actions automatiques:
1. Suppression features
2. Exclusion modèles futurs
3. Purge cache Redis
4. Log audit DPO
```

#### Droit à la Portabilité (Art. 20)
```bash
# Export format JSON/CSV
GET /gdpr/user/{user_id}/export?format=json
```

### 4.2 Délais de Traitement

- **Accès** : Immédiat (API automatisée)
- **Effacement** : 48h ouvrées
- **Portabilité** : Immédiat (API)
- **Opposition** : 72h ouvrées

## 5. ANALYSE D'IMPACT (AIPD/DPIA)

### 5.1 Nécessité et Proportionnalité

#### Nécessité
✅ **Objectif légitime** : Amélioration expérience client et performance commerciale  
✅ **Moyen approprié** : Segmentation comportementale non invasive  
✅ **Alternative moins intrusive** : Aucune avec efficacité comparable

#### Proportionnalité
✅ **Données minimales** : Uniquement comportement site  
✅ **Durée limitée** : 24 mois maximum  
✅ **Accès restreint** : Principe du moindre privilège  

### 5.2 Évaluation des Risques

| Risque | Probabilité | Impact | Score | Mesures |
|--------|-------------|--------|-------|---------|
| **Ré-identification** | Faible | Élevé | 6 | Pseudonymisation, agrégation |
| **Fuite de données** | Faible | Élevé | 6 | Chiffrement, monitoring |
| **Profilage abusif** | Moyen | Moyen | 6 | Limites segments, transparence |
| **Accès non autorisé** | Faible | Moyen | 4 | MFA, RBAC, audit |

### 5.3 Mesures Compensatoires

1. **Privacy by Design**
   - Pseudonymisation dès collecte
   - Features agrégées uniquement
   - Pas de scoring individuel

2. **Transparence**
   - Dashboard segments accessibles
   - Opt-out marketing disponible
   - Documentation publique

3. **Contrôle Utilisateur**
   - API self-service GDPR
   - Préférences granulaires
   - Suppression à la demande

## 6. GOUVERNANCE & CONFORMITÉ

### 6.1 Registre des Traitements

```yaml
Traitement: SEGMENTATION_CLIENT_2024
Finalité: Personnalisation expérience et marketing
Responsable: Amazing SAS
Sous-traitants:
  - AWS (hébergement)
  - Datadog (monitoring)
Base_légale: Intérêt légitime
Catégories_données:
  - Identifiants pseudonymisés
  - Comportement navigation
  - Historique transactionnel
Destinataires:
  - Service Marketing (segments)
  - Service BI (analytics)
Conservation: 24 mois
Transferts_hors_UE: Non
Mesures_sécurité:
  - Pseudonymisation SHA-256
  - Chiffrement AES-256
  - Accès RBAC + MFA
```

### 6.2 Documentation Technique

#### Architecture Sécurité
```
┌─────────────────────────────────────┐
│         Public Internet              │
└────────────┬────────────────────────┘
             │ TLS 1.3
     ┌───────▼────────┐
     │   WAF + CDN    │
     └───────┬────────┘
             │
     ┌───────▼────────┐     ┌──────────┐
     │   API Gateway  │────►│  Auth    │
     └───────┬────────┘     │  Service │
             │              └──────────┘
     ┌───────▼────────┐
     │  Segmentation  │
     │    Service     │
     └───────┬────────┘
             │ Encrypted
     ┌───────▼────────┐     ┌──────────┐
     │   Redshift     │◄────│  KMS     │
     │   (Encrypted)  │     │  Keys    │
     └────────────────┘     └──────────┘
```

### 6.3 Procédures DPO

#### Checklist Mensuelle
- [ ] Revue des accès et permissions
- [ ] Vérification logs d'audit
- [ ] Contrôle durées de conservation
- [ ] Test procédures GDPR
- [ ] Validation pseudonymisation

#### Incident Response
1. **Détection** : Alerting automatique
2. **Évaluation** : Criticité sous 2h
3. **Containment** : Isolation immédiate
4. **Notification** : CNIL sous 72h si requis
5. **Remediation** : Plan d'action sous 48h

## 7. FORMATIONS & SENSIBILISATION

### Programme de Formation

| Audience | Fréquence | Contenu |
|----------|-----------|---------|
| Data Team | Trimestrielle | Privacy engineering, RGPD technique |
| Marketing | Semestrielle | Utilisation éthique segments |
| Nouveaux arrivants | Onboarding | RGPD basics, procédures |

## 8. INDICATEURS DE CONFORMITÉ

### KPIs RGPD

```python
# Dashboard de conformité
kpis = {
    "pseudonymization_rate": "100%",
    "encryption_coverage": "100%",
    "gdpr_requests_sla": "98.5%",
    "data_retention_compliance": "100%",
    "access_reviews_completed": "12/12",
    "security_incidents": "0",
    "training_completion": "95%"
}
```

### Audit Trail

Tous les accès et modifications sont tracés :
```sql
SELECT 
    timestamp,
    user_id,
    action,
    data_category,
    purpose,
    ip_address
FROM audit_log
WHERE timestamp > NOW() - INTERVAL '90 days'
ORDER BY timestamp DESC;
```

## 9. CONTACTS & RESPONSABILITÉS

| Rôle | Contact | Responsabilités |
|------|---------|-----------------|
| **DPO** | dpo@amazing.com | Conformité RGPD globale |
| **Data Controller** | data-governance@amazing.com | Stratégie données |
| **Security Officer** | security@amazing.com | Sécurité technique |
| **Data Steward** | data-steward@amazing.com | Qualité & gouvernance |

## 10. RÉVISIONS & MISES À JOUR

| Version | Date | Modifications | Validé par |
|---------|------|---------------|------------|
| 1.0.0 | 2024-10-01 | Version initiale | DPO |
| 1.1.0 | 2024-11-15 | Ajout API GDPR | DPO + Legal |
| 1.2.0 | 2024-12-15 | Optimisation rétention | DPO |

---

**Dernière révision** : 15 Décembre 2024  
**Prochaine révision** : 15 Mars 2025  
**Classification** : Confidentiel - Usage Interne  

✅ **Document validé par** :
- DPO : _________________
- RSSI : _________________
- Direction Juridique : _________________