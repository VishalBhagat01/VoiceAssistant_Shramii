SELECT t.name AS technician, s.day, s.period, c.name AS customer,
       v.appliance, v.problem, c.address, v.landmark, v.status
FROM slots s JOIN technicians t ON t.id=s.technician_id
LEFT JOIN visits v ON v.slot_id=s.id
LEFT JOIN customers c ON c.id=v.customer_id
WHERE s.day=current_date+1
ORDER BY t.id, array_position(ARRAY['morning','midday','afternoon','evening'],s.period);
