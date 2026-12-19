STATUSES={'PASS','PARTIAL_PASS','FAIL','BLOCKED','NOT_RUN'}
def aggregate(statuses):
 if any(x not in STATUSES for x in statuses):raise ValueError('INVALID_STATUS')
 if not statuses:return 'NOT_RUN'
 if 'FAIL' in statuses:return 'FAIL'
 if 'BLOCKED' in statuses:return 'BLOCKED'
 if all(x=='PASS' for x in statuses):return 'PASS'
 if all(x=='NOT_RUN' for x in statuses):return 'NOT_RUN'
 return 'PARTIAL_PASS'
